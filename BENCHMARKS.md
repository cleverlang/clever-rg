# Benchmarks

clever-rg against ripgrep 15.2.0 (Homebrew), whole-process wall time, on an Apple M5 Max
(18 cores), files in the page cache. clever-rg at b97d4ab, src tree b2c16a4; raw log
`bench/results/round3-2026-11-24.txt`, made by `bench/bench.py CORPUS 5 5` under the host lock.
The commit after it changes only what follows a failed open (a walked symbolic link is
skipped, a named one reported) and `bin/clever-rg`; no row reaches either (the rows run
`out/clever-rg`, and at `b97d4ab` a walked link gave exit status 2, which would have failed
the rows' output check).
Reproduce: `bench/corpus.py DIR`, then `bench/bench.py DIR 5 5 > LOG` under
`../cleverlang/tools/heavy.sh`, then `bench/bench.py --report LOG`.

## Summary

**21 wins, 5 ties, 10 losses** over 36 rows (ratio = clever-rg's median launch / ripgrep's;
within 5% of 1 is a tie).

- **One large file: 20 wins, 2 ties** (22 rows of 200 MiB of code, logs and
  multilingual text). ripgrep searches a file on one thread; clever-rg reads it (one
  thread, 16 MiB windows, about 13 GB/s) and searches each window on every core with
  clever-regex. Patterns that cost CPU win by large factors:
  - `\b[A-Z]{4,}\b`: 0.03 (42 ms against 1.54 s). Most of
    that is ripgrep's cost on a Unicode word boundary: with ASCII boundaries
    (`(?-u:\b)`) ripgrep takes 275 ms and clever-rg 42 ms
    (0.15; `bench/claims.py`).
  - Unicode `\b\w+\b`: 0.08 (32 ms against 428 ms).
  - `\w+`, the regex rows, `\p{Greek}+` and `\p{Han}{3}`: 0.15–0.19.
  - Log extraction: 0.27–0.51.
  - Case-insensitive literals: 0.58–0.60; alternation 0.68; emoji 0.67.

  A plain literal is where reading costs what ripgrep's whole search does: 0.79–0.94
  (literals, printing every match, an inner literal). Ties: c/absent (1.03), c/word (1.02).
- **Many files: 9 losses** (1.29–2.48). Every file system call goes through
  Clever's `Fs` capability on one thread (a capability is used by one task; `Fs` has no
  `split`), and each call resolves its path afresh. ripgrep walks and reads on 12 threads,
  its default on this host.
  - cleverlang's own tree (2,948 files after its ignore files, 42 MB): clever-rg
    57–62 ms, ripgrep 26–29 ms.
  - A synthetic tree of 12,753 files (120 MB): 245–265 ms
    against 100–206 ms. The regex row is closest (1.29):
    there the search, which clever-rg runs in parallel, weighs more.
  - With `-j18` ripgrep is 0–6% faster on these rows, and 21% on the synthetic regex row,
    so every row still loses (table below).

  The kernel's `openat` per file dominates clever-rg's profile. With `-j1`, clever-rg's
  literal over cleverlang's tree takes 52 ms with one task and 58 ms with its
  default 24: the walk and the reads on the main thread, not the search, set its time.
- **One thread each (`-j1`): 1 win, 3 ties, 1 loss.**
  - 1/c-literal: 1.00 (tie; 23 ms against 23 ms)
  - 1/c-regex: 1.00 (tie; 264 ms against 264 ms)
  - 1/u-words: 0.25 (win; 105 ms against 411 ms)
  - 1/m-literal: 1.10 (loss; 52 ms against 47 ms)
  - 1/m-regex: 1.04 (tie; 84 ms against 80 ms)

  `1/u-words` is clever-regex against Rust regex inside ripgrep, one thread each.

What would close the many-file gap is in cleverlang's runtime, not here: a splittable
read-only `Fs` view for parallel tasks, a batched directory read with entry types, closing
directory handles, and `mmap` (docs/DESIGN.md).

## Method

- **Engines.** ripgrep 15.2.0 with its defaults: 12 threads on this host, by
  `rg --debug`. clever-rg `out/clever-rg` (`tools/build.sh`: `clever c --exe`, strict
  translation validation, every `@noabort(strict)` obligation required) with
  `CLEVER_ROOT=/` and its default of 24 tasks on the work-stealing pool (18 threads). The
  `-j1` rows give both one thread (clever-rg: one task).
- **Agreement first.** Before a row is timed, clever-rg's output and exit status are
  compared with `rg --sort path`'s, byte for byte; every row agreed.
- **Measure.** 5 rounds; in each, each engine runs the row 5 times as separate processes
  (stdout and stdin `/dev/null`), the engines' order alternating between rounds. The tables
  give the median and minimum of the 25 launches, the ratio of medians, the rounds
  clever-rg's median was faster, and the spread (90th / 10th percentile).
- **Host load.** Other work shares this host. Before each row the runner waited for the
  1-minute load average to fall below 6. The log records the load seen
  (3.9–6.0) and the waits (1 row waited, up to 15 s). A "bimodal"
  flag in the tables marks an engine whose slowest launch took over 1.5 times its fastest. This round's flags: c/regex (clever-rg: 1 of 25 launches); c/upper-word (ripgrep: 1 of 25 launches); u/suffix (clever-rg: 1 of 25 launches); m/absent (clever-rg: 1 of 25 launches). The medians in the tables are unaffected by such single launches.
- **Earlier rounds.** Round 1 (`round1-2026-11-24.txt`, `src/` tree `1dd10d7`, before an
  unsound inner-literal extraction was fixed) and round 2 (`round2-2026-11-24.txt`, `a62bbbf`,
  before the long-line and error fixes) gave the same 21 / 5 / 10. Round 1's first rows
  ran under heavy load (ripgrep's `c/literal` median 36.0 ms, against 22.6 ms in round 2),
  which flattered clever-rg's single-file literal ratios (0.78 against 0.91).

## Corpora

`bench/corpus.py` writes them outside any git repository, so that no parent ignore file
applies.

| corpus | what | SHA-256 |
|---|---|---|
| `code.txt` | 209,734,424 bytes: cleverlang's text sources (`.lean .clvr .md .c .py`, NUL-free) in path order, repeated to 200 MiB, so its literal counts repeat about 15 times | `5eb8a1f5c978eec2…` |
| `logs.txt` | 209,715,262 bytes of seeded synthetic web-server logs | `7ecf80769f362035…` |
| `uni.txt` | 213,909,453 bytes: clever-regex's seeded multilingual corpus (synthetic sentences of real words in eight scripts), repeated | `3559b0eb35a9fc7d…` |
| `tree/` | cleverlang's text sources copied 8 times into one tree with a `.git` and a `.gitignore` ignoring `*.tmp` (a tenth of the files): 12,753 files, 119,692,406 bytes | |
| `cleverlang` | the cleverlang repository itself, its ignore files respected (2,948 files searched) | |

## Rows

| row | where | arguments |
|---|---|---|
| c/literal | corpus | `-c theorem code.txt` |
| c/absent | corpus | `-c zqxjzqxj code.txt` |
| c/ci | corpus | `-c -i theorem code.txt` |
| c/alt | corpus | `-c theorem\|lemma\|example code.txt` |
| c/word | corpus | `-c -w par code.txt` |
| c/regex | corpus | `-c [A-Z][a-z]+[0-9]{2,} code.txt` |
| c/upper-word | corpus | `-c \b[A-Z]{4,}\b code.txt` |
| c/ident | corpus | `-c \w+ code.txt` |
| c/call | corpus | `-c [a-z]+_[a-z]+_[a-z]+\( code.txt` |
| c/print | corpus | `-n PikeVM code.txt` |
| c/print-many | corpus | `-n theorem code.txt` |
| l/ipv4 | corpus | `-c \b(?:\d{1,3}\.){3}\d{1,3}\b logs.txt` |
| l/level | corpus | `-c -i error\|warn logs.txt` |
| l/date | corpus | `-c 2026-0[1-6]-1[0-9]T logs.txt` |
| l/path | corpus | `-c GET\s/api/v1/[a-z]+ logs.txt` |
| u/literal | corpus | `-c Шерлок uni.txt` |
| u/ci | corpus | `-c -i шерлок uni.txt` |
| u/suffix | corpus | `-c \b\w+ость\b uni.txt` |
| u/greek | corpus | `-c \p{Greek}+ uni.txt` |
| u/emoji | corpus | `-c \p{Emoji_Presentation} uni.txt` |
| u/words | corpus | `-c \b\w+\b uni.txt` |
| u/han | corpus | `-c \p{Han}{3} uni.txt` |
| m/literal | cleverlang | `-c theorem` |
| m/ci | cleverlang | `-c -i todo` |
| m/regex | cleverlang | `-c [A-Z][a-z]+[0-9]{2,}` |
| m/list | cleverlang | `-l unsafe` |
| m/absent | cleverlang | `-c zqxjzqxj` |
| m/print | cleverlang | `-n PikeVM` |
| t/literal | tree | `-c theorem` |
| t/regex | tree | `-c \b[A-Z]{4,}\b` |
| t/list | tree | `-l fun` |
| 1/c-literal | corpus | `-j1 -c theorem code.txt` |
| 1/c-regex | corpus | `-j1 -c [A-Z][a-z]+[0-9]{2,} code.txt` |
| 1/u-words | corpus | `-j1 -c \b\w+\b uni.txt` |
| 1/m-literal | cleverlang | `-j1 -c theorem` |
| 1/m-regex | cleverlang | `-j1 -c [A-Z][a-z]+[0-9]{2,}` |

## Results

### One large file (200 MiB)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| c/literal | 22.8 ms (22.1 ms) | 20.2 ms (20.0 ms) | **0.89** (win) | 5/5 | 1.07 / 1.07 |  |
| c/absent | 20.0 ms (19.5 ms) | 20.6 ms (19.7 ms) | **1.03** (tie) | 0/5 | 1.07 / 1.16 |  |
| c/ci | 35.8 ms (34.8 ms) | 20.6 ms (19.6 ms) | **0.58** (win) | 5/5 | 1.05 / 1.14 |  |
| c/alt | 35.6 ms (34.7 ms) | 24.3 ms (23.6 ms) | **0.68** (win) | 5/5 | 1.06 / 1.06 |  |
| c/word | 31.0 ms (30.1 ms) | 31.6 ms (30.1 ms) | **1.02** (tie) | 2/5 | 1.09 / 1.11 |  |
| c/regex | 262.9 ms (260.8 ms) | 40.5 ms (39.7 ms) | **0.15** (win) | 5/5 | 1.01 / 1.16 | clever-rg bimodal? |
| c/upper-word | 1538.0 ms (1505.8 ms) | 41.7 ms (41.0 ms) | **0.03** (win) | 5/5 | 1.31 / 1.20 | rg bimodal? |
| c/ident | 204.7 ms (192.8 ms) | 33.6 ms (31.4 ms) | **0.16** (win) | 5/5 | 1.18 / 1.21 |  |
| c/call | 269.2 ms (264.3 ms) | 41.9 ms (40.4 ms) | **0.16** (win) | 5/5 | 1.03 / 1.05 |  |
| c/print | 24.9 ms (23.5 ms) | 22.2 ms (21.6 ms) | **0.89** (win) | 5/5 | 1.13 / 1.04 |  |
| c/print-many | 31.0 ms (28.4 ms) | 24.6 ms (23.5 ms) | **0.79** (win) | 5/5 | 1.24 / 1.10 |  |
| l/ipv4 | 140.0 ms (130.6 ms) | 37.2 ms (36.3 ms) | **0.27** (win) | 5/5 | 1.06 / 1.08 |  |
| l/level | 53.9 ms (51.4 ms) | 23.1 ms (22.3 ms) | **0.43** (win) | 5/5 | 1.08 / 1.06 |  |
| l/date | 63.5 ms (60.7 ms) | 32.2 ms (31.2 ms) | **0.51** (win) | 5/5 | 1.05 / 1.08 |  |
| l/path | 50.5 ms (47.4 ms) | 25.4 ms (24.4 ms) | **0.50** (win) | 5/5 | 1.10 / 1.10 |  |
| u/literal | 24.4 ms (22.9 ms) | 21.1 ms (19.7 ms) | **0.86** (win) | 5/5 | 1.15 / 1.11 |  |
| u/ci | 39.4 ms (36.7 ms) | 23.6 ms (22.1 ms) | **0.60** (win) | 5/5 | 1.13 / 1.19 |  |
| u/suffix | 22.1 ms (20.6 ms) | 20.8 ms (19.5 ms) | **0.94** (win) | 5/5 | 1.15 / 1.12 | clever-rg bimodal? |
| u/greek | 161.3 ms (156.2 ms) | 30.4 ms (29.1 ms) | **0.19** (win) | 5/5 | 1.05 / 1.08 |  |
| u/emoji | 33.1 ms (31.3 ms) | 22.1 ms (21.1 ms) | **0.67** (win) | 5/5 | 1.10 / 1.15 |  |
| u/words | 427.7 ms (410.3 ms) | 32.2 ms (30.7 ms) | **0.08** (win) | 5/5 | 1.06 / 1.12 |  |
| u/han | 253.1 ms (244.0 ms) | 40.6 ms (39.8 ms) | **0.16** (win) | 5/5 | 1.04 / 1.04 |  |

### Many files

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| m/literal | 26.2 ms (24.7 ms) | 58.4 ms (54.9 ms) | **2.23** (loss) | 0/5 | 1.09 / 1.13 |  |
| m/ci | 25.9 ms (24.1 ms) | 57.8 ms (54.5 ms) | **2.24** (loss) | 0/5 | 1.11 / 1.10 |  |
| m/regex | 28.9 ms (26.6 ms) | 62.1 ms (60.2 ms) | **2.15** (loss) | 0/5 | 1.12 / 1.06 |  |
| m/list | 26.4 ms (24.5 ms) | 58.1 ms (55.1 ms) | **2.20** (loss) | 0/5 | 1.10 / 1.05 |  |
| m/absent | 25.7 ms (24.1 ms) | 58.8 ms (56.2 ms) | **2.29** (loss) | 0/5 | 1.09 / 1.11 | clever-rg bimodal? |
| m/print | 25.5 ms (23.8 ms) | 57.3 ms (55.1 ms) | **2.25** (loss) | 0/5 | 1.09 / 1.07 |  |
| t/literal | 100.1 ms (97.7 ms) | 248.5 ms (240.1 ms) | **2.48** (loss) | 0/5 | 1.04 / 1.05 |  |
| t/regex | 205.5 ms (200.6 ms) | 265.1 ms (259.2 ms) | **1.29** (loss) | 0/5 | 1.04 / 1.07 |  |
| t/list | 165.1 ms (162.8 ms) | 245.3 ms (239.9 ms) | **1.49** (loss) | 0/5 | 1.02 / 1.05 |  |

### One thread each (`-j1`)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| 1/c-literal | 23.4 ms (22.6 ms) | 23.4 ms (21.9 ms) | **1.00** (tie) | 2/5 | 1.07 / 1.10 |  |
| 1/c-regex | 264.4 ms (260.1 ms) | 263.8 ms (259.8 ms) | **1.00** (tie) | 4/5 | 1.05 / 1.05 |  |
| 1/u-words | 411.1 ms (403.6 ms) | 104.7 ms (100.5 ms) | **0.25** (win) | 5/5 | 1.02 / 1.06 |  |
| 1/m-literal | 47.4 ms (45.4 ms) | 52.3 ms (50.5 ms) | **1.10** (loss) | 0/5 | 1.08 / 1.07 |  |
| 1/m-regex | 80.3 ms (77.7 ms) | 83.7 ms (81.4 ms) | **1.04** (tie) | 1/5 | 1.08 / 1.06 |  |

## ripgrep's own options

`bench/claims.py`, log `bench/results/claims-2026-11-24.txt` (5 rounds of 5 launches per
variant, outputs compared first; load 4.61 before).

**Threads.** ripgrep picks 12 threads on this 18-core host. Given `-j18`:

| row | ripgrep default (12 threads) | ripgrep `-j18` | clever-rg | clever-rg / ripgrep `-j18` |
|---|---:|---:|---:|---|
| m/literal | 25.2 ms | 25.1 ms | 55.9 ms | **2.23** |
| m/regex | 27.4 ms | 26.7 ms | 59.8 ms | **2.24** |
| t/literal | 97.4 ms | 92.3 ms | 238.5 ms | **2.58** |
| t/regex | 271.2 ms | 213.0 ms | 260.4 ms | **1.22** |
| t/list | 167.3 ms | 156.5 ms | 242.4 ms | **1.55** |

In this run ripgrep's default `t/regex` was noisy (fastest launch 201 ms, median 271 ms;
206 ms in the main log), so its 21% overstates what `-j18` gains there.

**Memory maps.** `c/literal`: default 21.8 ms, `--mmap`
21.7 ms, `--no-mmap` 22.0 ms; `c/regex`:
260.8, 261.2 and 261.9 ms. How ripgrep reads a single file
does not move its time here.

**Unicode word boundaries.** `\b[A-Z]{4,}\b` with ASCII boundaries
(`(?-u:\b)[A-Z]{4,}(?-u:\b)`, same counts): ripgrep 275.2 ms,
clever-rg 41.6 ms.

## What this does not cover

- ripgrep is Homebrew's prebuilt 15.2.0, not a build from source with
  `-C target-cpu=native`. GNU grep is not installed on this host (only BSD grep) and is not
  compared.
- The many-file corpora are cleverlang's tree (2,948 files, 42 MB after its ignore files)
  and a synthetic tree of 12,753 files (120 MB), not a multi-hundred-MB tree. With the
  per-file cost measured here, a larger tree would lose by about the same ratio.
- The `cleverlang` rows run on a repository other work was changing during the run: each
  row's outputs agreed when it was checked, but the tree is not frozen.
- Output to a pipe or `/dev/null` only: terminal output (colours, headings) is not built.

## Tried and rejected

- **A 128 MiB batch**: a 200 MiB literal search took 24.8 ms, against 18.5 ms with 16 MiB
  windows. The larger buffer's pages fault in as it fills; the smaller one's are reused.
- **Opening each walked entry instead of asking its size first** (a directory fails to
  open, so the size probe is saved for files): no change on either tree. The kernel's
  `openat` per file, not the probe, is the cost.
- **Recounting a window's newlines on the main thread for `-n`**: 35 ms on 200 MiB; the
  tasks' own counts give 23 ms.
