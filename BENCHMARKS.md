# Benchmarks

clever-rg against ripgrep 15.2.0 (Homebrew), whole-process wall time, on an Apple M5 Max
(18 cores), files in the page cache. clever-rg at commit `1d22709` (`src/` tree `a62bbbf`),
raw log `bench/results/round2-2026-11-24.txt`, made by `bench/bench.py CORPUS 5 5` under the
host lock. Reproduce: `bench/corpus.py DIR`, then `bench/bench.py DIR 5 5 > LOG` under
`../cleverlang/tools/heavy.sh`, then `bench/bench.py --report LOG`.

## Summary

**21 wins, 5 ties, 10 losses** over 36 rows (ratio = clever-rg's median launch / ripgrep's;
within 5% of 1 is a tie).

- **One large file: 20 wins, 2 ties, no loss** (22 rows of 200 MiB of code, logs and
  multilingual text). ripgrep searches a file on one thread (and maps it); clever-rg reads it
  (one thread, 16 MiB windows, about 13 GB/s) and searches each window on every core with
  clever-regex. So patterns that cost CPU win by large factors:
  - `\b[A-Z]{4,}\b`: 0.03 (41 ms against 1.56 s). ripgrep's DFA gives up on a Unicode
    word boundary; clever-regex's does not.
  - Unicode `\b\w+\b`: 0.07 (31 ms against 416 ms).
  - `\w+`, the regex rows, `\p{Greek}+` and `\p{Han}{3}`: 0.15–0.18.
  - Log extraction: 0.27–0.52.
  - Case-insensitive literals: 0.57–0.59. Alternation 0.69, emoji 0.65.

  A plain literal is where reading costs what ripgrep's whole search does: 0.82–0.92
  (literals, printing every match, an inner literal). The two ties are an absent literal
  (1.00) and `-w par` (0.99).
- **Many files: 9 losses** (1.29–2.47). Every file system call goes through Clever's `Fs`
  capability on one thread (a capability is used by one task; `Fs` has no `split`), and
  each call resolves its path afresh; ripgrep walks and reads on 18 threads.
  - cleverlang's own tree (2,948 files after its ignore files, 42 MB): clever-rg 56–60 ms,
    ripgrep 24–28 ms.
  - A synthetic tree of 12,753 files (120 MB): 241–264 ms against 98–206 ms. The regex row
    is closest, since there the search, which clever-rg runs in parallel, weighs more.

  The kernel's `openat` per file dominates clever-rg's profile. With `-j1` clever-rg's
  literal over cleverlang's tree takes 54 ms, about what it takes on all cores (56 ms): the
  walk and the reads, not the search, set its time.
- **One thread each (`-j1`): 1 win, 3 ties, 1 loss.**
  - Win: Unicode `\b\w+\b`, 0.25 (clever-regex against Rust regex inside ripgrep).
  - Ties: a literal and a regex on one file (1.02, 1.00), and the regex over cleverlang's
    tree (1.03).
  - Loss: the literal over cleverlang's tree (1.10).

What would close the many-file gap is in cleverlang's runtime, not here: a splittable
read-only `Fs` view for parallel tasks, a batched directory read with entry types, closing
directory handles, and `mmap` (docs/DESIGN.md).

## Method

- **Engines.** ripgrep 15.2.0 with its defaults (all cores). clever-rg `out/clever-rg`
  (`tools/build.sh`: `clever c --exe`, strict translation validation, every
  `@noabort(strict)` obligation required) with `CLEVER_ROOT=/` and its default of 24 tasks
  on the work-stealing pool (18 threads). The `-j1` rows give both one thread (clever-rg:
  one task).
- **Agreement first.** Before a row is timed, clever-rg's output and exit status are
  compared with `rg --sort path`'s, byte for byte; every row agreed.
- **Measure.** 5 rounds; in each, each engine runs the row 5 times as separate processes
  (stdout and stdin `/dev/null`), the engines' order alternating between rounds. The tables
  give the median and minimum of the 25 launches, the ratio of medians, the rounds
  clever-rg's median was faster, and the spread (90th / 10th percentile).
- **Host load.** Other work shares this host. Before each row the runner waited for the
  1-minute load average to fall below 6; the log records the load seen (5.2–6.0) and the
  waits (12 rows waited, up to 390 s). The two "bimodal" flags are host noise, not
  clever-rg:
  - `c/upper-word`: all four slow clever-rg launches (79–273 ms against 41 ms) fall in
    round 4, where ripgrep's launches also slowed (to 1.67 and 1.80 s from 1.55 s).
  - `u/words`: one launch of 48 ms against 30 ms.
- **Round 1** (`bench/results/round1-2026-11-24.txt`, code before the fixes in `1d22709`,
  whose rows the fixes did not touch) gave the same 21 / 5 / 10. Its first rows ran under
  heavy load (ripgrep's `c/literal` median 36.0 ms against 22.6 ms here), which made
  clever-rg's single-file literal ratios look better (0.78) than this round's (0.91).

## Corpora

`bench/corpus.py` writes them outside any git repository, so that no parent ignore file
applies.

| corpus | what | SHA-256 |
|---|---|---|
| `code.txt` | 209,734,424 bytes: cleverlang's text sources (`.lean .clv .md .c .py`, NUL-free) in path order, repeated to 200 MiB, so its literal counts repeat about 15 times | `5eb8a1f5c978eec2…` |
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
| c/literal | 22.6 ms (22.0 ms) | 20.6 ms (20.1 ms) | **0.91** (win) | 5/5 | 1.06 / 1.04 |  |
| c/absent | 21.1 ms (19.7 ms) | 21.1 ms (20.5 ms) | **1.00** (tie) | 3/5 | 1.08 / 1.06 |  |
| c/ci | 36.0 ms (35.2 ms) | 20.5 ms (19.8 ms) | **0.57** (win) | 5/5 | 1.04 / 1.06 |  |
| c/alt | 35.9 ms (35.1 ms) | 24.7 ms (23.9 ms) | **0.69** (win) | 5/5 | 1.08 / 1.04 |  |
| c/word | 32.0 ms (30.4 ms) | 31.6 ms (30.4 ms) | **0.99** (tie) | 4/5 | 1.07 / 1.10 |  |
| c/regex | 264.2 ms (259.8 ms) | 40.1 ms (39.0 ms) | **0.15** (win) | 5/5 | 1.03 / 1.06 |  |
| c/upper-word | 1562.0 ms (1531.9 ms) | 41.3 ms (40.5 ms) | **0.03** (win) | 5/5 | 1.05 / 4.54 | clever-rg bimodal? |
| c/ident | 196.7 ms (191.2 ms) | 32.4 ms (31.1 ms) | **0.16** (win) | 5/5 | 1.08 / 1.11 |  |
| c/call | 278.8 ms (263.8 ms) | 42.9 ms (40.2 ms) | **0.15** (win) | 5/5 | 1.06 / 1.11 |  |
| c/print | 24.0 ms (23.2 ms) | 21.5 ms (20.6 ms) | **0.89** (win) | 5/5 | 1.08 / 1.06 |  |
| c/print-many | 30.5 ms (29.0 ms) | 25.1 ms (23.5 ms) | **0.82** (win) | 5/5 | 1.06 / 1.10 |  |
| l/ipv4 | 140.3 ms (133.6 ms) | 37.2 ms (35.6 ms) | **0.27** (win) | 5/5 | 1.04 / 1.09 |  |
| l/level | 51.9 ms (51.0 ms) | 21.9 ms (21.1 ms) | **0.42** (win) | 5/5 | 1.07 / 1.06 |  |
| l/date | 62.2 ms (60.6 ms) | 31.2 ms (30.3 ms) | **0.50** (win) | 5/5 | 1.06 / 1.07 |  |
| l/path | 47.4 ms (46.1 ms) | 24.5 ms (23.5 ms) | **0.52** (win) | 5/5 | 1.15 / 1.11 |  |
| u/literal | 22.6 ms (21.9 ms) | 19.2 ms (18.4 ms) | **0.85** (win) | 5/5 | 1.04 / 1.06 |  |
| u/ci | 36.2 ms (35.6 ms) | 21.2 ms (20.2 ms) | **0.59** (win) | 5/5 | 1.04 / 1.07 |  |
| u/suffix | 21.1 ms (20.3 ms) | 19.3 ms (18.6 ms) | **0.92** (win) | 5/5 | 1.05 / 1.07 |  |
| u/greek | 156.5 ms (154.9 ms) | 28.6 ms (27.7 ms) | **0.18** (win) | 5/5 | 1.02 / 1.06 |  |
| u/emoji | 31.3 ms (30.4 ms) | 20.4 ms (19.8 ms) | **0.65** (win) | 5/5 | 1.06 / 1.07 |  |
| u/words | 416.3 ms (411.1 ms) | 30.6 ms (29.7 ms) | **0.07** (win) | 5/5 | 1.03 / 1.09 | clever-rg bimodal? |
| u/han | 242.6 ms (241.0 ms) | 39.0 ms (38.2 ms) | **0.16** (win) | 5/5 | 1.01 / 1.03 |  |

### Many files

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| m/literal | 25.4 ms (23.5 ms) | 55.9 ms (55.1 ms) | **2.20** (loss) | 0/5 | 1.09 / 1.03 |  |
| m/ci | 25.1 ms (23.5 ms) | 55.7 ms (54.6 ms) | **2.22** (loss) | 0/5 | 1.10 / 1.03 |  |
| m/regex | 28.0 ms (26.3 ms) | 59.9 ms (58.0 ms) | **2.14** (loss) | 0/5 | 1.08 / 1.08 |  |
| m/list | 25.5 ms (23.3 ms) | 55.8 ms (54.5 ms) | **2.19** (loss) | 0/5 | 1.10 / 1.04 |  |
| m/absent | 24.2 ms (22.7 ms) | 55.9 ms (54.1 ms) | **2.30** (loss) | 0/5 | 1.08 / 1.07 |  |
| m/print | 24.4 ms (23.2 ms) | 56.0 ms (54.5 ms) | **2.30** (loss) | 0/5 | 1.09 / 1.05 |  |
| t/literal | 98.1 ms (95.1 ms) | 241.9 ms (237.7 ms) | **2.47** (loss) | 0/5 | 1.05 / 1.08 |  |
| t/regex | 205.6 ms (194.6 ms) | 264.4 ms (255.2 ms) | **1.29** (loss) | 0/5 | 1.10 / 1.26 |  |
| t/list | 164.0 ms (158.9 ms) | 240.6 ms (232.3 ms) | **1.47** (loss) | 0/5 | 1.07 / 1.09 |  |

### One thread each (`-j1`)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| 1/c-literal | 22.9 ms (22.2 ms) | 23.3 ms (22.0 ms) | **1.02** (tie) | 0/5 | 1.05 / 1.06 |  |
| 1/c-regex | 264.3 ms (261.8 ms) | 263.3 ms (261.0 ms) | **1.00** (tie) | 4/5 | 1.03 / 1.02 |  |
| 1/u-words | 409.7 ms (404.3 ms) | 104.1 ms (101.3 ms) | **0.25** (win) | 5/5 | 1.02 / 1.04 |  |
| 1/m-literal | 48.9 ms (48.2 ms) | 53.7 ms (52.5 ms) | **1.10** (loss) | 0/5 | 1.13 / 1.07 |  |
| 1/m-regex | 81.2 ms (80.0 ms) | 84.0 ms (82.7 ms) | **1.03** (tie) | 0/5 | 1.02 / 1.05 |  |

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
