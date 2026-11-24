# clever-rg: design

A line-oriented recursive searcher in Clever, with ripgrep's defaults and output, built
on clever-regex (`../clever-regex/src`, package `regex`, imported unchanged) for every
match. Everything that touches files goes through the `Fs` capability; the cores that
decide what a line, a binary file and an ignored path are, are `@noabort(strict)`.

This document starts from what was measured before any code was written (2026-11-24,
Apple M5 Max, 18 cores, files in the page cache), because those measurements decide what
clever-rg can and cannot win.

## What the platform allows (measured)

**Reading through `Fs`.** The runtime (`cleverlang/runtime/clever_io.c`) confines every
path to the run's root (`CLEVER_ROOT`, else the current directory), refuses `.` and `..`
components, and resolves each path from the view's directory with one
`openat(O_NOFOLLOW | O_DIRECTORY)` per component, under one process-wide mutex. A
directory listing is `entry(dir, k, name)`, the k-th name in byte order, served from a
one-directory cache.

| walk of cleverlang (23,347 files, no ignore files), no reading | time |
|---|---:|
| full paths from the root, `isDir` + `open` per entry | 3,373 ms (130 µs per entry) |
| one view per directory (`withUnder`), names listed first, `fileSize` then `isDir` | 126 ms (5.4 µs per file) |
| ripgrep `--files -j1` (directory entry types, no stat) | 60 ms |
| the same walk reading every byte (2 GB) | 612 ms |

So clever-rg walks with one view per directory and single-component paths. Two limits
originally applied:

- **One I/O thread (lifted via `Fs.split()` + `scope { spawn }`).** Initially `Fs` had no
  `split`, forcing all opens, reads and directory listings onto one thread while ripgrep
  used 12. With `Fs.split()` and lock-free `Fs` directory descriptors + per-thread directory
  listing caches in cleverlang's runtime (`runtime/clever_io.c`), `src/mt.clv` splits `Fs`
  across 6 workers by default (matching M5 Max's 6 Super Cores; `-j N` overrides up to 16,
  `-j1` keeps the single-threaded path). It expands the search root 2 levels breadth-first
  into subtree jobs claimed via lock-free `Atomic<U64>`, slices large flat directories
  (such as `tests/cases` with 1,640 flat files) dynamically across workers via `SlicePool`
  (128-entry chunks), searches each file in worker-local buffers, and merges results in
  deterministic component path order (`rg --sort path`).
- **No recursion through views.** `withUnder` lends a view to a lambda, and a recursive
  cycle through the template has no measure, so the walker is generated: one function per
  depth level (`tools/gen_walk.py`, 64 levels; deeper directories are skipped, with a
  message). Each view pins a directory descriptor for the rest of the run (`openDir` has no
  close), so the soft limit on open files bounds the directories visited: one that cannot be
  opened is reported and gives exit status 2. `bin/clever-rg` raises the soft limit.

What remains in cleverlang's runtime to close the last 6–14% on literal-only tree walks is
a batched directory read with entry types (`d_type`), closing directory handles, and `mmap`
(or `readAt` relative to a directory handle).

**Searching in parallel.** `par for` over `chunksExact(const)` gives each task its own
chunk of a preallocated buffer: its clever-regex workspace (4.8 MiB; 8 MiB per task in the spike, 12 MiB as built) and
its output records; the haystack and the program are shared through `&`. A spike over a
210 MB file of source code (lines with a match, counts identical to ripgrep's):

| pattern | read (one thread) | search, 1 task | search, 18 tasks | ripgrep total |
|---|---:|---:|---:|---:|
| `theorem` | 16 ms | 9.7 ms | 2.1 ms | 20 ms |
| `[A-Z][a-z]+[0-9]{2,}` | 16 ms | 248 ms | 21.6 ms | 260 ms |
| `\b[A-Z]{4,}\b` | 16 ms | 250 ms | 19.5 ms | 1,590 ms |
| `\w+` | 16 ms | 141 ms | 14.2 ms | 190 ms |
| `(?i)th[a-z]+em\b` | 16 ms | 93 ms | 16.6 ms | 120 ms |

ripgrep searches one file on one thread; clever-rg reads it (13 GB/s, a copy)
and searches it on every core. So a single large file with a pattern that costs CPU is
where clever-rg wins by a wide margin, and a literal in a single file is about even (the
read alone costs what ripgrep's whole search does). On cleverlang's own tree with its
ignore files (2,948 files, 42 MB) ripgrep takes 30–40 ms with its default 12 threads and 90–100 ms on
one; clever-rg's single-threaded walk and read was estimated at about 30 ms, so that case was
expected near a tie, and trees of hundreds of MB in many files to favour ripgrep. As built
it takes 56 ms against ripgrep's 25 ms: the estimate counted the walk and the reads but not
opening each file, which the kernel's `openat` per path component dominates
(BENCHMARKS.md).

## Semantics: ripgrep's, line by line

clever-rg answers what ripgrep 15.2.0 answers with its defaults (checked on probes, then by
`tests/diff.py` against `rg` itself):

- **Lines.** A match never contains a line terminator (`\n`), and anchors are per line:
  `\s+`, `[^x]` and `\W` stop at `\n`; `^`, `$`, `\A`, `\z` match at line starts and ends. A
  regex that holds a newline literal is an error (exit 2), as in ripgrep: a raw newline,
  `\n`, a numbered escape of it (`\x0a`, `\x{A}`, `\u000A`, `\U0000000a`), or a class that
  is a newline alone. A class with other members is allowed (ripgrep removes the newline
  from it; here the line rule means it never matches).
- **Regex.** clever-regex in Unicode mode without UTF-8 mode (flags 32: `regex::bytes` with
  Unicode, which is what ripgrep uses), plus `(?m)` so `^` and `$` are line anchors in a
  buffer. `-i` adds `(?i)` (simple case folding, like ripgrep); `-F` escapes the pattern;
  `-w` is `\b{start-half}(?:P)\b{end-half}`.
- **Whole-buffer search, per-line truth.** A file (or a batch of files, each ending in
  `\n`) is searched as one haystack. Every match that ripgrep finds inside one line is also
  a match of the buffer search (the only look-arounds are line anchors and word boundaries,
  and `\n` is a non-word byte), so the leftmost buffer match starts no later than any line
  match. Rule: take the line L holding the start of the buffer match; if the match holds no
  `\n`, L matches; otherwise search L alone, and search the rest of the range line by line
  (a pattern that can match a newline would otherwise be searched to the range's end once
  per line: quadratic). Patterns whose buffer meaning is narrower than the line meaning
  (`\A`, `\z`, an inline flag group that turns a flag off, such as `(?-m)` or `(?s-m:..)`)
  are searched line by line throughout.
- **Files.** Hidden files and directories (`.` names) are skipped; `.gitignore` (inside a git
  repository: a `.git` in the directory or a parent), `.git/info/exclude`, the global
  excludes file (`$XDG_CONFIG_HOME/git/ignore` or `~/.config/git/ignore`), `.ignore` and
  `.rgignore` are respected in ripgrep's order: a higher kind decides first (`.rgignore`
  over `.ignore` over `.gitignore` over `.git/info/exclude` over the global file, at any
  depth), then within a kind the deepest file with a matching rule and its last matching
  line; files in parent directories of the search root count too. Symbolic links are not
  followed. Paths named on the command line are searched even when ignored; a named symbolic
  link is not followed either (`Fs` opens no link; ripgrep follows it): it is reported, exit 2.
- **Binary files.** A file found by the walk that holds a NUL byte is skipped silently.
  ripgrep reads 64 KiB buffers and stops at the first buffer holding a NUL: a NUL in the first
  64 KiB gives the same result; when the first NUL comes later, ripgrep's answers for the
  file depend on its buffers (it prints the matching lines before them, with a warning), and
  clever-rg's differ (a documented difference).
  A file larger than a batch is skipped from the window that holds its first NUL. A file
  named on the command line is searched whole; if it holds a NUL and matches, clever-rg
  prints `binary file matches (found "\0" byte around offset N)` (N the first NUL) instead
  of lines, as ripgrep does; `-c` and `-l` count and list it normally.
- **Output** (ripgrep's when stdout is not a terminal): `path:line`, with `-n`
  `path:N:line`, the path left out when one file is searched; `-c` `path:count` (files
  with no match left out), `-l` paths. A missing final newline is supplied. Paths are as
  given (`dir/x`, `./x`), and without a path argument relative to `.` without the `./`.
  Exit status 2 after any error (a path that cannot be opened or listed, even with
  matches), else 0 with a match and 1 without, as in ripgrep.
- **Order.** Files in byte order of names, depth first, so the output is deterministic and
  equal to `rg --sort path`; ripgrep's default order depends on its threads.

## Structure

| file | what | |
|---|---|---|
| `core/lines.clv` (package `rgcore`) | newline masks and counts a word at a time, the first and last newline and the first NUL of a word, line bounds, a vector byte search | `@noabort(strict)`, 8 laws |
| `core/glob.clv` (package `rgcore`) | ignore files parsed into rules (with their kind and depth) in an arena; a path's verdict: components matched by globs, `**` by a bit-parallel component automaton, ripgrep's precedence | `@noabort(strict)`, 7 laws |
| `src/search.clv` | one task's search of a byte range: whole-range search under the line rule, a required literal first when there is one, line by line after a match crosses lines | `@noabort(strict)` |
| `src/mt.clv` | multi-threaded directory walker via `Fs.split()` + `scope { spawn }`, 2-level BFS fan-out, lock-free `Atomic<U64>` job stealing, `SlicePool` for flat directories, deterministic component-order output merge | |
| `src/walk.clv` | the walker, generated by `tools/gen_walk.py`: one function per depth level (`walk64..walk1`, `walkSub64..walkSub1`, `descend64..descend1`) | |
| `src/main.clv` | `suspend fun main(io)`: options, the regex and the required literal, ancestor probing, batches and windows, `par for`, output | |

`rgcore` has no dependencies so that its laws can be proven on their own: proving a file of
a package whose manifest lists std and clever-regex builds a model of both and exhausts
memory.

**Batches.** The main thread reads files into one batch buffer of 16 MiB (each file followed
by `\n` when it lacks one; file table: start, end, flags, line base; at most 4,096 files),
then searches it: the batch is cut into T byte ranges at line starts (T = `-j`, default
`$CLEVER_THREADS` or 24, fewer for a small batch, at least 256 KiB each), one `par for` task
per range. A task has a 12 MiB workspace chunk (the regex's clever-regex workspace in its
first 6 MiB, the required literal's in the rest: a workspace serves one program at a time)
and 2 MiB of records (line start and line number, or file and count); when its records are
full it stops at a line start and the main thread finishes the range. A file larger than the
batch is read and searched in 16 MiB windows that end after a line. A window without a
newline before the file's end doubles the buffer (up to 1 GiB, beyond which a line is
searched in pieces). A window's newline count comes from its tasks, for the next window's
line numbers. The 16 MiB buffer's pages are reused across windows and batches (a
128 MiB one cost page faults: 24.8 ms against 18.5 ms on a 200 MiB literal search).

**Required literal.** When every match must contain a literal of 3 bytes or more (a
conservative scan of the pattern text: top level only, no alternation, no inline flags, no
construct it does not model), its occurrences are searched first (memmem through a
clever-regex program of their own) and the regex runs on each occurrence's line alone, as
ripgrep does with an inner literal: exact, since every line with a match holds the literal.

**Totality.** The cores take their inputs as `&Bytes` and write only into the buffers they
are given; every loop has a measure, every index is checked or masked, so all 25 core
functions carry `@noabort(strict)` and `clever checks` finds 0 trap sites in `rgcore` or
the search core (`rg::searchRange`, `nextMatchLine`, `lineAlone`, `fileOf`). The glue
(`main`, `mt`, batching, reading, output and the generated walker) is not `@noabort`:
`clever checks --target c` leaves 1,003 distinct source sites (3,820 total sites across
monomorphised instantiations, 2,909 in `rg::*`), so a violated check there ends the
process with a trap rather than undefined behaviour.

## Proofs and tests

`proof by bv` proves claims over fixed-width words, not loops, so the laws are about the
word-level steps the loops are built from (15 laws, `tools/prove.sh core/lines.clv` and
`core/glob.clv`):

- **Line counting:** the newline mask of a word is exact; a word's count is the sum of its
  eight byte comparisons; the masks of a 64-byte block, shifted, do not overlap; the
  population count is the sum of the bits.
- **Newline-boundary slicing and binary detection:** the first and the last newline of a
  word (from the lowest and highest mask bit, counted by the population count) hold a
  newline and no earlier, or later, byte does; a word without newlines gives index 8; the
  first NUL of a word holds a zero byte and no earlier byte does.
- **Gitignore matching:** the component automaton's step is monotone, a `**` state survives
  every component, without `**` the step is the matched states shifted by one, and the
  closure over `**` is idempotent when no two `**` are adjacent (as the parser guarantees);
  the byte-range test is the two comparisons; the precedence decision is the highest kind's
  verdict, and none without a match.

That the loops compose these steps correctly is tested, not proven: `tests/diff.py`
compares clever-rg with `rg --sort path` (output and exit status) on cleverlang's tree,
Unicode corpora, 300 generated trees of ignore files, a 20 MB file (lines crossed by
matches, record overflow, per-line patterns), a 40 MB line, unreadable files and
directories, newline literals and 400 generated patterns; `tests/core`
checks the component glob matcher against Python's `fnmatch` and the line functions
against Python.

## Not built

`-o`, context lines (`-A/-B/-C`), multiline search, `-g` globs, type filters, encodings other
than UTF-8 (ripgrep transcodes UTF-16 with a BOM), colours and headings (terminal output),
`--sort` other than path, symlink following (`-L`), preprocessors, compressed files.
