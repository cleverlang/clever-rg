# Benchmarks

clever-rg against ripgrep 15.2.0 (Homebrew), whole-process wall time, on an Apple M5 Max
(18 cores), files in the page cache. clever-rg's `src/` tree `1dd10d7` (code as of commit
`dec3875`; the log names `7598b61`, the same tree before a documentation-only history
rewrite), raw log `bench/results/round1-2026-11-24.txt`, made by `bench/bench.py CORPUS 5 5`
under the host lock (`bench/corpus.py` writes the corpora; their SHA-256 sums are in the
log). Reproduce: `bench/corpus.py DIR`, then `bench/bench.py DIR 5 5 > LOG` under
`../cleverlang/tools/heavy.sh`, then `bench/bench.py --report LOG`.

## Summary

**21 wins, 5 ties, 10 losses** over 36 rows (ratio = clever-rg's median launch / ripgrep's;
within 5% of 1 is a tie).

- **One large file: 20 wins, 2 ties, no loss** (22 rows of 200 MiB of code, logs and
  multilingual text). ripgrep searches a file on one thread (and maps it); clever-rg reads it
  (one thread, 16 MiB windows, about 13 GB/s) and searches each window on every core with
  clever-regex. So patterns that cost CPU win by large factors: `\b[A-Z]{4,}\b` 0.03 (1.70
  s against 46 ms: ripgrep's DFA gives up on a Unicode word boundary, clever-regex's does
  not), Unicode `\b\w+\b` 0.07, `\w+`, `\p{Greek}+`, `\p{Han}{3}` and the regex
  rows 0.15–0.26, log extraction 0.26–0.51, case-insensitive literals 0.54–0.58. A plain
  literal is where reading costs what ripgrep's whole search does: 0.78–0.93 (literals,
  printing every match, an inner literal), and the two ties are an absent literal (1.01)
  and `-w par` (0.97).
- **Many files: 9 losses** (1.25–2.56). Every file system call goes through Clever's `Fs`
  capability on one thread (a capability is used by one task; `Fs` has no `split`), and
  each call resolves its path afresh; ripgrep walks and reads on 18 threads. On
  cleverlang's own tree (2,948 files after its ignore files, 42 MB) clever-rg takes 55–59
  ms, ripgrep 24–27 ms; on a synthetic tree of 12,753 files (120 MB) 242–256 ms against
  98–205 ms (the regex row is closest: there the search, which clever-rg runs in parallel,
  weighs more). The kernel's `openat` per file dominates clever-rg's profile.
- **One thread each (`-j1`): 1 win, 3 ties, 1 loss.** Unicode `\b\w+\b` 0.25 (clever-regex
  against Rust regex inside ripgrep); a literal and a regex on one file tie (1.02, 1.00),
  the regex over cleverlang's tree ties (1.01), its literal loses (1.08).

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
  clever-rg's median was faster, and the spread (90th / 10th percentile). Before each row the
  runner waited for the 1-minute load average to fall below 6 (other work shares this host;
  the log records the load seen: 5.0–5.9; the first row waited 440 s). The first rows
  (`c/literal`, `c/absent`) still show a wide spread for both engines.
- **Corpora** (`bench/corpus.py`, outside any git repository so that no parent ignore file
  applies): `code.txt`, cleverlang's text sources in path order repeated to 200 MiB (so its
  literal counts repeat 15 times); `logs.txt`, 200 MiB of seeded synthetic web-server logs;
  `uni.txt`, clever-regex's seeded multilingual corpus (synthetic sentences of real words in
  eight scripts) repeated to 204 MiB; `tree/`, cleverlang's text sources copied 8 times
  into a tree with a `.git` and a `.gitignore` that ignores a tenth of the files; and the
  cleverlang repository itself.

## Results

### One large file (200 MiB)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| c/literal | 36.0 ms (30.3 ms) | 28.0 ms (25.3 ms) | **0.78** (win) | 5/5 | 1.34 / 1.24 | rg bimodal?, clever-rg bimodal? |
| c/absent | 28.9 ms (25.4 ms) | 29.3 ms (24.0 ms) | **1.01** (tie) | 3/5 | 1.34 / 1.33 |  |
| c/ci | 46.8 ms (43.2 ms) | 25.3 ms (24.2 ms) | **0.54** (win) | 5/5 | 1.13 / 1.09 |  |
| c/alt | 43.4 ms (38.3 ms) | 27.4 ms (26.1 ms) | **0.63** (win) | 5/5 | 1.25 / 1.14 |  |
| c/word | 40.2 ms (37.2 ms) | 39.1 ms (35.8 ms) | **0.97** (tie) | 4/5 | 1.18 / 1.13 |  |
| c/regex | 284.6 ms (274.3 ms) | 43.9 ms (42.0 ms) | **0.15** (win) | 5/5 | 1.14 / 1.12 |  |
| c/upper-word | 1702.4 ms (1661.8 ms) | 46.2 ms (43.0 ms) | **0.03** (win) | 5/5 | 1.07 / 1.15 |  |
| c/ident | 193.5 ms (190.0 ms) | 31.8 ms (30.6 ms) | **0.16** (win) | 5/5 | 1.05 / 1.08 |  |
| c/call | 267.4 ms (264.7 ms) | 43.4 ms (39.4 ms) | **0.16** (win) | 5/5 | 1.16 / 1.16 |  |
| c/print | 24.0 ms (23.2 ms) | 21.3 ms (20.6 ms) | **0.89** (win) | 5/5 | 1.05 / 1.05 |  |
| c/print-many | 29.4 ms (28.4 ms) | 23.3 ms (22.7 ms) | **0.79** (win) | 5/5 | 1.06 / 1.05 |  |
| l/ipv4 | 136.4 ms (132.0 ms) | 35.8 ms (34.7 ms) | **0.26** (win) | 5/5 | 1.08 / 1.06 |  |
| l/level | 52.5 ms (51.9 ms) | 22.3 ms (21.8 ms) | **0.43** (win) | 5/5 | 1.02 / 1.04 |  |
| l/date | 61.6 ms (60.3 ms) | 30.9 ms (29.7 ms) | **0.50** (win) | 5/5 | 1.05 / 1.03 |  |
| l/path | 46.9 ms (46.0 ms) | 24.1 ms (23.5 ms) | **0.51** (win) | 5/5 | 1.02 / 1.05 |  |
| u/literal | 22.8 ms (22.0 ms) | 19.2 ms (18.6 ms) | **0.84** (win) | 5/5 | 1.07 / 1.09 | clever-rg bimodal? |
| u/ci | 36.1 ms (35.8 ms) | 21.1 ms (20.4 ms) | **0.58** (win) | 5/5 | 1.02 / 1.05 |  |
| u/suffix | 20.6 ms (20.0 ms) | 19.1 ms (18.4 ms) | **0.93** (win) | 5/5 | 1.05 / 1.05 |  |
| u/greek | 156.6 ms (154.4 ms) | 28.6 ms (27.7 ms) | **0.18** (win) | 5/5 | 1.02 / 1.05 |  |
| u/emoji | 31.2 ms (30.4 ms) | 19.9 ms (19.4 ms) | **0.64** (win) | 5/5 | 1.04 / 1.04 |  |
| u/words | 411.1 ms (407.0 ms) | 29.9 ms (28.8 ms) | **0.07** (win) | 5/5 | 1.02 / 1.09 |  |
| u/han | 240.4 ms (239.3 ms) | 38.7 ms (37.7 ms) | **0.16** (win) | 5/5 | 1.01 / 1.05 |  |

### Many files

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| m/literal | 24.7 ms (23.6 ms) | 55.7 ms (54.3 ms) | **2.25** (loss) | 0/5 | 1.07 / 1.04 |  |
| m/ci | 24.3 ms (23.0 ms) | 55.5 ms (53.8 ms) | **2.29** (loss) | 0/5 | 1.08 / 1.04 |  |
| m/regex | 26.9 ms (25.6 ms) | 59.0 ms (58.0 ms) | **2.20** (loss) | 0/5 | 1.08 / 1.03 |  |
| m/list | 24.8 ms (23.2 ms) | 55.3 ms (54.5 ms) | **2.23** (loss) | 0/5 | 1.11 / 1.05 |  |
| m/absent | 24.0 ms (22.7 ms) | 57.1 ms (55.3 ms) | **2.38** (loss) | 0/5 | 1.09 / 1.07 |  |
| m/print | 24.0 ms (22.8 ms) | 56.4 ms (55.1 ms) | **2.35** (loss) | 0/5 | 1.11 / 1.07 |  |
| t/literal | 98.2 ms (96.4 ms) | 251.5 ms (235.2 ms) | **2.56** (loss) | 0/5 | 1.04 / 1.21 |  |
| t/regex | 204.9 ms (192.4 ms) | 255.5 ms (251.9 ms) | **1.25** (loss) | 0/5 | 1.10 / 1.08 |  |
| t/list | 160.9 ms (157.4 ms) | 241.8 ms (236.4 ms) | **1.50** (loss) | 0/5 | 1.05 / 1.03 |  |

### One thread each (`-j1`)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| 1/c-literal | 22.8 ms (22.6 ms) | 23.3 ms (22.6 ms) | **1.02** (tie) | 0/5 | 1.02 / 1.04 |  |
| 1/c-regex | 261.9 ms (260.8 ms) | 262.8 ms (259.7 ms) | **1.00** (tie) | 1/5 | 1.01 / 1.02 |  |
| 1/u-words | 410.5 ms (405.9 ms) | 103.3 ms (100.5 ms) | **0.25** (win) | 5/5 | 1.02 / 1.05 |  |
| 1/m-literal | 50.7 ms (48.6 ms) | 54.8 ms (53.9 ms) | **1.08** (loss) | 0/5 | 1.06 / 1.03 |  |
| 1/m-regex | 86.3 ms (82.8 ms) | 86.8 ms (85.2 ms) | **1.01** (tie) | 2/5 | 1.14 / 1.08 |  |

## What this does not cover

- ripgrep is Homebrew's prebuilt 15.2.0 (`features:+pcre2`), not a build from source with
  `-C target-cpu=native`; GNU grep is not installed on this host (only BSD grep) and is not
  compared.
- The many-file corpora are cleverlang's tree (2,948 files, 42 MB after its ignore files)
  and a synthetic tree of 12,753 files (120 MB), not a multi-hundred-MB tree.
- Output to a pipe or `/dev/null` only: terminal output (colours, headings) is not built.

## Tried and rejected

- **A 128 MiB batch**: a 200 MiB literal search took 24.8 ms, against 18.5 ms with 16 MiB
  windows (the larger buffer's pages fault in as it fills; the smaller one's are reused).
- **Opening each walked entry instead of asking its size first** (a directory fails to
  open, so the size probe is saved for files): no change on either tree. The kernel's
  `openat` per file, not the probe, is the cost.
- **Recounting a window's newlines on the main thread for `-n`**: 35 ms on 200 MiB; the
  tasks' own counts give 23 ms.
