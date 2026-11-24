# clever-rg

A recursive line searcher with ripgrep's defaults and output, written in
[Clever](../cleverlang) on [clever-regex](../clever-regex) (imported as a package,
unchanged). It walks directories in parallel through Clever's confined `Fs` capability
(`Fs.split()` + `scope { spawn }`), respects `.gitignore`, `.ignore`, `.rgignore`,
`.git/info/exclude` and the global excludes file, skips hidden and binary files, merges
outputs into deterministic `rg --sort path` order, and searches single large files across
all cores with `par for`, one clever-regex workspace per task.

- **ripgrep's answers.** Output and exit status agree with ripgrep 15.2.0
  (`rg --sort path`) byte for byte on 4,187 differential cases (`tests/diff.py --full`):
  cleverlang's own tree with its ignore files, multilingual corpora, 300 generated trees of
  ignore-file rules, a 20 MB file of matches across lines, a 40 MB line, unreadable files
  and directories, newline literals, and 400 generated patterns. The documented differences are below.
- **Total cores.** Line scanning, binary detection, gitignore parsing and matching, and the
  per-task search are `@noabort(strict)` (25 functions): under `CLEVER_TV=strict` the
  compiler proves no bounds, overflow, shift or unwrap trap is left in them (0 trap sites
  in `rgcore` and `rg::(searchRange|nextMatchLine|lineAlone|fileOf)`), and that nothing in
  them allocates or recurses. There is no `unsafe` anywhere. The glue (`main`, `mt`,
  batching, reading, output, the generated walker) is not `@noabort`: `clever checks --target c`
  leaves 1,003 distinct source sites (3,820 total sites across monomorphised instantiations,
  2,909 in `rg::*`), so a violated check there ends the process with a trap, never undefined
  behaviour.
- **Kernel-proven laws.** 15 laws are `proven (clever kernel)` by `proof by bv`, from an
  empty proof cache in the gate. Each claim is bit-blasted, CaDiCaL refutes its negation, and
  Lean's verified checker checks the LRAT certificate; the translation of a word claim from
  Core is proven in Lean (cleverlang's `docs/guides/PROOF_STATUS.md`). They are not Lean
  proofs of the laws themselves: a second proof in Lean (`clever prove --via lean`) ran past
  12 GB on `core/lines.clv` and was stopped. They cover the word-level steps the loops are
  built from, not the loops, which are tested:
  - the exact newline mask of a word, word and block newline counts, and the population count;
  - the first and last newline of a word, and its first NUL (newline-boundary slicing, binary
    detection);
  - the gitignore `**` automaton's step: monotone, `**` states persist, glob steps exact,
    idempotent closure;
  - the byte-range test;
  - the ignore-file precedence decision.
- **Confined.** Every file access goes through `Fs`: paths are resolved one component at a
  time without following symbolic links, so nothing outside the root it is given is ever
  opened.

## Use

```sh
tools/build.sh                         # out/clever-rg (strict translation validation, --require-noabort)
bin/clever-rg -n 'fn\s+\w+' src        # or: CLEVER_ROOT=/ out/clever-rg ... (see Directories below)
```

`clever-rg [OPTIONS] PATTERN [PATH ...]` with `-i`, `-F`, `-w`, `-c`, `-l`, `-n`, `-N`,
`-H`, `--no-filename`, `-j N`, `--hidden`, `--no-ignore` (`-u`), `-e PATTERN`, `--`.
Without a path it searches `.`. The regex syntax is clever-regex's, which is Rust regex's
(regex-syntax 0.8) in Unicode mode, as ripgrep's.

`CLEVER_ROOT=/` makes the file system root the capability's root (absolute paths, ignore
files in parent directories, the global excludes file); `bin/clever-rg` sets it and the
physical working directory. Without it the root is the current directory and paths must
stay below it.

## Differences from ripgrep

- **A binary file found by the walk is skipped when it holds a NUL anywhere.** ripgrep
  stops at the first 64 KiB buffer holding a NUL, so when the first NUL comes later it prints
  the matches before it, with a warning. Files named on the command line behave as in
  ripgrep (`binary file matches (found "\0" byte around offset N)`).
- **Order.** Always byte order of names, depth first: what `rg --sort path` prints.
  ripgrep's default order depends on its threads.
- **Standard input is never searched.** ripgrep searches it when no path is given and
  stdin is not a terminal.
- **The working directory must be reachable without symbolic links.** On macOS `/tmp` and
  `/var` are links; `bin/clever-rg` passes the physical path.
- **A line longer than 1 GiB** is searched in 1 GiB pieces. A huge file's window buffer
  grows to hold a long line up to that size; ripgrep grows its buffer without a limit.
- **Error messages.** The exit status is ripgrep's: 2 after any error, even with matches.
  The messages differ, because `Fs` reports no errno:
  - a file that cannot be opened is reported as `cannot be opened`, or as `No such file or
    directory` when it has gone;
  - a directory that cannot be listed is reported as `cannot be read`.

  ripgrep names the OS error. clever-rg prints its messages after the results.
- **Symbolic links named on the command line are not followed** (`Fs` opens no link):
  clever-rg reports them and exits 2, where ripgrep searches their targets. Links found by the
  walk are skipped, as in ripgrep.
- **Directories.** One descriptor stays open per directory visited (the `Fs` runtime has no
  way to close one), so the soft limit on open files bounds the directories a search can
  visit; a directory past it is reported and gives exit status 2. `bin/clever-rg` raises the
  soft limit as far as the hard limit allows. `out/clever-rg` run directly from a shell at
  macOS's common default of 256 fails on larger trees: the 1,425-directory benchmark tree
  reports 19 directories it could not open. Directories nested more than 64 levels below a
  search root are skipped, with a message.
- **Configuration.** Only the default global excludes path is read
  (`$XDG_CONFIG_HOME/git/ignore`, else `~/.config/git/ignore`), not `core.excludesFile`.
- **Not built:** `-o`, context lines, multiline search, `-g` globs, file types, encodings
  other than UTF-8, colours and headings, `-L`, preprocessors, compressed files.

## Performance

Against ripgrep 15.2.0 on an Apple M5 Max, clever-rg wins 27, ties 6 and loses 3 of 36 rows
(up from 21 wins, 5 ties and 10 losses when directory traversal was single-threaded).
BENCHMARKS.md has every row, the method and the raw log (`bench/results/round4-mt-2026-11-25.txt`).

- **One large file:** 20 wins, 2 ties, no loss. clever-rg searches each 16 MiB window on every
  core; ripgrep searches a file on one thread.
  - CPU-bound patterns run at 0.03–0.19 of ripgrep's time: `\b[A-Z]{4,}\b` takes 40 ms
    against 1.51 s (ripgrep's cost on a Unicode word boundary; with ASCII boundaries the
    ratio is 0.14), Unicode `\b\w+\b` 30 ms against 410 ms.
  - Literals, printing and inner literals run at 0.79–0.94.
- **Many files:** 6 wins, 0 ties, 3 losses (0.63–1.14, down from 0 wins and 9 losses at
  1.29–2.48 when single-threaded). Directory traversal splits `Fs` across 6 workers by
  default (`Fs.split()` + `scope { spawn }`, matching the 6 Super Cores) with lock-free
  `Atomic<U64>` job stealing and `SlicePool` chunking of large flat directories.
  - Wins: `m/literal` (0.83, 21.5 ms vs 25.8 ms), `m/ci` (0.87), `m/regex` (0.92),
    `m/list` (0.88), `t/regex` (0.63, 117 ms vs 185 ms), `t/list` (0.67, 99 ms vs 148 ms).
  - Remaining close losses: `m/absent` (1.06), `m/print` (1.11), `t/literal` (1.14).
- **One thread each (`-j1`):** 1 win, 4 ties, no loss (`1/u-words` 0.28; `1/m-literal` 1.03,
  `1/m-regex` 1.01, `1/c-literal` 1.00, `1/c-regex` 1.02).

## Layout

| path | what |
|---|---|
| `core/` | package `rgcore`, no dependencies: `lines.clv` (newlines, line bounds, NUL search, 8 laws), `glob.clv` (gitignore rules and matching, 7 laws), `testapi.clv` (exports for the unit tests) |
| `src/` | package `rg`: `main.clv` (options, batches, output), `mt.clv` (multi-threaded `Fs.split()` + `scope { spawn }` walker, `SlicePool`, deterministic merge), `search.clv` (one task's search), `walk.clv` (generated by `tools/gen_walk.py`: one walker function per depth level) |
| `tests/` | `run.sh` (the gate), `diff.py` (against ripgrep), `core/` (unit tests) |
| `bench/` | `corpus.py`, `bench.py`, `rows.tsv`, `claims.py` (ripgrep's threads, memory maps, word boundaries), `report_md.py` (writes BENCHMARKS.md from the logs), `results/` (raw logs) |
| `docs/DESIGN.md` | the design, from measurements of the platform |

## Tests

`tests/run.sh` (`--full` for every case) checks, in order:

1. The generated walker is current.
2. The 15 laws are proven.
3. Builds pass with `CLEVER_TV=strict` and `--require-noabort`.
4. There is no trap site in the cores.
5. The unit tests pass: the glob matcher against Python's `fnmatch`, and the line functions
   against Python.
6. `tests/diff.py` agrees with ripgrep.

Heavy steps hold the host lock through `../cleverlang/tools/heavy.sh`.
