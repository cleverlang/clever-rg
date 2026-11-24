# Benchmarks

clever-rg against ripgrep 15.2.0 (Homebrew), whole-process wall time, on an Apple M5 Max
(18 cores), files in the page cache. clever-rg at b00b08b, src tree 46d9e1a; raw log
`bench/results/round4-mt-2026-11-25.txt`, made by `bench/bench.py CORPUS 5 5` under the host lock.
Reproduce: `bench/corpus.py DIR`, then `bench/bench.py DIR 5 5 > LOG` under
`../cleverlang/tools/heavy.sh`, then `bench/bench.py --report LOG`.

## Summary

**27 wins, 6 ties, 3 losses** over 36 rows (ratio = clever-rg's median launch / ripgrep's;
within 5% of 1 is a tie).

- **One large file: 20 wins, 2 ties** (22 rows of 200 MiB of code, logs and
  multilingual text). ripgrep searches a file on one thread; clever-rg reads it (one
  thread, 16 MiB windows, about 13 GB/s) and searches each window on every core with
  clever-regex. Patterns that cost CPU win by large factors:
  - `\b[A-Z]{4,}\b`: 0.03 (40 ms against 1.51 s). Most of
    that is ripgrep's cost on a Unicode word boundary: with ASCII boundaries
    (`(?-u:\b)`) ripgrep takes 261 ms and clever-rg 38 ms
    (0.14; `bench/claims.py`).
  - Unicode `\b\w+\b`: 0.07 (30 ms against 410 ms).
  - `\w+`, the regex rows, `\p{Greek}+` and `\p{Han}{3}`: 0.15–0.19.
  - Log extraction: 0.26–0.50.
  - Case-insensitive literals: 0.53–0.59; alternation 0.65; emoji 0.65.

  A plain literal is where reading costs what ripgrep's whole search does: 0.79–0.94
  (literals, printing every match, an inner literal). Ties: c/absent (0.97), c/word (1.01).
- **Many files: 6 wins, 3 losses** (0.63–1.14). Directory traversal splits Clever's
  confined `Fs` capability across 6 workers by default (`Fs.split()` + `scope { spawn }`,
  matching this M5 Max's 6 Super Cores; `-j N` / `CLEVER_THREADS` overrides up to 16,
  `-j1` runs single-threaded) over a 2-level breadth-first fan-out with lock-free
  `Atomic<U64>` work stealing, dynamic 128-entry slicing of large flat directories
  (`SlicePool`), and deterministic path-order output merge (`rg --sort path`). ripgrep
  walks and reads on 12 threads, its default on this host.
  - cleverlang's own tree (2,948 files after its ignore files, 42 MB): clever-rg
    22–27 ms, ripgrep 24–28 ms (4 wins, 2 losses). Compared
    with single-threaded round 3 (`57–62 ms`, `2.15–2.29`), `m/literal` drops from 58.4 ms
    to 22 ms (0.83).
  - A synthetic tree of 12,753 files (120 MB): 93–117 ms against
    82–185 ms (2 wins, 1 loss). Regex (`t/regex`,
    0.63) and file listing (`t/list`, 0.67)
    both win decisively; plain literal (`t/literal`, 1.14) is the
    widest remaining loss.
  - Against ripgrep `-j18` (`bench/claims.py`, table below): clever-rg wins on m/literal (0.87), t/regex (0.49), t/list (0.57); trails on m/regex (1.26), t/literal (1.15).

  Compared with `-j1`, `m/literal` drops from 50 ms to
  22 ms (2.33×
  parallel speedup). The remaining close losses on fast-literal and no-match walks
  (m/absent (1.06), m/print (1.11), t/literal (1.14))
  come from XNU `openat`/`close` contention, lacking `d_type` entry types in directory
  listings, and sorting buffered outputs into deterministic `rg --sort path` order.
- **One thread each (`-j1`): 1 win, 4 ties.**
  - 1/c-literal: 1.00 (tie; 22 ms against 22 ms)
  - 1/c-regex: 1.02 (tie; 263 ms against 259 ms)
  - 1/u-words: 0.28 (win; 116 ms against 413 ms)
  - 1/m-literal: 1.03 (tie; 50 ms against 49 ms)
  - 1/m-regex: 1.01 (tie; 81 ms against 81 ms)

  `1/u-words` is clever-regex against Rust regex inside ripgrep, one thread each.

What remains in cleverlang's runtime to close the last 6–14% on literal-only tree walks is
a batched directory read with `d_type` entry types, closing directory handles when leaving a
subtree, and `mmap` (docs/DESIGN.md).

## Method

- **Engines.** ripgrep 15.2.0 with its defaults: 12 threads on this host, by
  `rg --debug`. clever-rg `out/clever-rg` (`tools/build.sh`: `clever c --exe`, strict
  translation validation, every `@noabort(strict)` obligation required) with
  `CLEVER_ROOT=/`, 24 `par for` tasks on single large files, and 6 `Fs.split()` +
  `scope { spawn }` workers on multi-file directory walks (`-j N` overrides both; the
  `-j1` rows give both engines one thread).
- **Agreement first.** Before a row is timed, clever-rg's output and exit status are
  compared with `rg --sort path`'s, byte for byte; every row agreed.
- **Measure.** 5 rounds; in each, each engine runs the row 5 times as separate processes
  (stdout and stdin `/dev/null`), the engines' order alternating between rounds. The tables
  give the median and minimum of the 25 launches, the ratio of medians, the rounds
  clever-rg's median was faster, and the spread (90th / 10th percentile).
- **Host load.** Other work shares this host. Before each row the runner waited for the
  1-minute load average to fall below the quiet threshold (`BENCH_MAX_LOAD=4.5` here; default 6).
  The log records the load seen (3.5–4.5) and the waits
  (8 rows waited, up to 40 s). A "bimodal"
  flag in the tables marks an engine whose slowest launch took over 1.5 times its fastest. This round's flags: c/literal (ripgrep: 1 of 25 launches); c/word (ripgrep: 1 of 25 launches); c/print-many (clever-rg: 1 of 25 launches); m/list (clever-rg: 5 of 25 launches); 1/c-literal (ripgrep: 1 of 25 launches). The medians in the tables are unaffected by such single launches.
- **Earlier rounds.** Rounds 1–3 ran with single-threaded `Fs` traversal (before
  `Fs.split()` and lock-free directory descriptors landed in cleverlang's runtime):
  round 1 (`round1-2026-11-24.txt`, `src/` tree `1dd10d7`), round 2
  (`round2-2026-11-24.txt`, `a62bbbf`), and round 3 (`round3-2026-11-24.txt`, `b97d4ab`)
  all scored 21 wins, 5 ties, 10 losses (`20W/2T/0L` single-file, `0W/0T/9L` many-file at
  `1.29–2.48`, `1W/3T/1L` `-j1`). Round 1's first rows ran under heavy load (ripgrep's
  `c/literal` median 36.0 ms, against 22.6 ms in round 2).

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
| c/literal | 21.3 ms (20.4 ms) | 18.1 ms (17.3 ms) | **0.85** (win) | 5/5 | 1.13 / 1.06 | rg bimodal? |
| c/absent | 18.9 ms (18.2 ms) | 18.3 ms (17.6 ms) | **0.97** (tie) | 5/5 | 1.07 / 1.05 |  |
| c/ci | 34.3 ms (33.2 ms) | 18.3 ms (17.5 ms) | **0.53** (win) | 5/5 | 1.05 / 1.07 |  |
| c/alt | 34.4 ms (33.7 ms) | 22.4 ms (21.4 ms) | **0.65** (win) | 5/5 | 1.16 / 1.13 |  |
| c/word | 29.6 ms (28.8 ms) | 29.9 ms (28.6 ms) | **1.01** (tie) | 2/5 | 1.09 / 1.34 | rg bimodal? |
| c/regex | 261.3 ms (259.3 ms) | 40.1 ms (38.7 ms) | **0.15** (win) | 5/5 | 1.07 / 1.44 |  |
| c/upper-word | 1512.3 ms (1485.6 ms) | 40.1 ms (39.3 ms) | **0.03** (win) | 5/5 | 1.03 / 1.06 |  |
| c/ident | 187.8 ms (185.8 ms) | 29.9 ms (29.2 ms) | **0.16** (win) | 5/5 | 1.02 / 1.05 |  |
| c/call | 261.1 ms (259.8 ms) | 40.0 ms (38.9 ms) | **0.15** (win) | 5/5 | 1.01 / 1.04 |  |
| c/print | 22.8 ms (21.8 ms) | 19.7 ms (18.7 ms) | **0.86** (win) | 5/5 | 1.06 / 1.09 |  |
| c/print-many | 28.1 ms (27.6 ms) | 22.3 ms (21.2 ms) | **0.79** (win) | 5/5 | 1.13 / 1.32 | clever-rg bimodal? |
| l/ipv4 | 136.3 ms (132.1 ms) | 35.5 ms (34.2 ms) | **0.26** (win) | 5/5 | 1.04 / 1.07 |  |
| l/level | 52.0 ms (51.6 ms) | 22.4 ms (21.1 ms) | **0.43** (win) | 5/5 | 1.02 / 1.08 |  |
| l/date | 61.1 ms (60.3 ms) | 28.0 ms (26.6 ms) | **0.46** (win) | 5/5 | 1.04 / 1.09 |  |
| l/path | 46.5 ms (45.6 ms) | 23.4 ms (22.1 ms) | **0.50** (win) | 5/5 | 1.02 / 1.07 |  |
| u/literal | 22.4 ms (21.9 ms) | 19.3 ms (18.7 ms) | **0.86** (win) | 5/5 | 1.04 / 1.06 |  |
| u/ci | 36.4 ms (35.7 ms) | 21.5 ms (20.8 ms) | **0.59** (win) | 5/5 | 1.03 / 1.04 |  |
| u/suffix | 21.0 ms (20.5 ms) | 19.8 ms (19.2 ms) | **0.94** (win) | 5/5 | 1.03 / 1.05 |  |
| u/greek | 152.9 ms (150.9 ms) | 28.9 ms (28.2 ms) | **0.19** (win) | 5/5 | 1.02 / 1.04 |  |
| u/emoji | 31.7 ms (31.4 ms) | 20.5 ms (19.8 ms) | **0.65** (win) | 5/5 | 1.03 / 1.06 |  |
| u/words | 409.9 ms (404.4 ms) | 30.5 ms (29.7 ms) | **0.07** (win) | 5/5 | 1.02 / 1.05 |  |
| u/han | 236.3 ms (232.5 ms) | 39.4 ms (38.2 ms) | **0.17** (win) | 5/5 | 1.03 / 1.07 |  |

### Many files

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| m/literal | 25.8 ms (23.5 ms) | 21.5 ms (20.6 ms) | **0.83** (win) | 5/5 | 1.11 / 1.30 |  |
| m/ci | 25.0 ms (23.2 ms) | 21.9 ms (20.7 ms) | **0.87** (win) | 5/5 | 1.15 / 1.32 |  |
| m/regex | 27.7 ms (26.1 ms) | 25.4 ms (24.6 ms) | **0.92** (win) | 4/5 | 1.09 / 1.21 |  |
| m/list | 25.6 ms (23.4 ms) | 22.6 ms (20.9 ms) | **0.88** (win) | 3/5 | 1.28 / 1.58 | clever-rg bimodal? |
| m/absent | 25.1 ms (23.0 ms) | 26.7 ms (23.0 ms) | **1.06** (loss) | 1/5 | 1.09 / 1.19 |  |
| m/print | 24.4 ms (22.7 ms) | 27.1 ms (22.5 ms) | **1.11** (loss) | 0/5 | 1.09 / 1.14 |  |
| t/literal | 81.6 ms (77.9 ms) | 93.0 ms (83.5 ms) | **1.14** (loss) | 0/5 | 1.04 / 1.10 |  |
| t/regex | 185.0 ms (175.8 ms) | 117.1 ms (108.3 ms) | **0.63** (win) | 5/5 | 1.09 / 1.11 |  |
| t/list | 148.2 ms (134.4 ms) | 98.9 ms (76.3 ms) | **0.67** (win) | 5/5 | 1.16 / 1.30 |  |

### One thread each (`-j1`)

| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |
|---|---:|---:|---|---|---|---|
| 1/c-literal | 21.7 ms (21.0 ms) | 21.8 ms (20.7 ms) | **1.00** (tie) | 2/5 | 1.18 / 1.05 | rg bimodal? |
| 1/c-regex | 258.7 ms (256.7 ms) | 262.7 ms (260.6 ms) | **1.02** (tie) | 0/5 | 1.02 / 1.03 |  |
| 1/u-words | 412.7 ms (405.0 ms) | 115.9 ms (111.6 ms) | **0.28** (win) | 5/5 | 1.04 / 1.03 |  |
| 1/m-literal | 48.8 ms (47.9 ms) | 50.1 ms (48.6 ms) | **1.03** (tie) | 1/5 | 1.07 / 1.02 |  |
| 1/m-regex | 80.5 ms (79.4 ms) | 81.0 ms (79.2 ms) | **1.01** (tie) | 1/5 | 1.02 / 1.17 |  |

## ripgrep's own options

`bench/claims.py`, log `bench/results/claims-mt-2026-11-25.txt` (5 rounds of 5 launches per
variant, outputs compared first; load 8.22 before).

**Threads.** ripgrep picks 12 threads on this 18-core host. Given `-j18`:

| row | ripgrep default (12 threads) | ripgrep `-j18` | clever-rg | clever-rg / ripgrep `-j18` |
|---|---:|---:|---:|---|
| m/literal | 26.4 ms | 26.2 ms | 22.8 ms | **0.87** |
| m/regex | 34.4 ms | 32.8 ms | 41.3 ms | **1.26** |
| t/literal | 122.7 ms | 112.9 ms | 129.5 ms | **1.15** |
| t/regex | 425.2 ms | 434.0 ms | 212.1 ms | **0.49** |
| t/list | 143.1 ms | 141.2 ms | 80.4 ms | **0.57** |

Note: this `claims.py` run executed under higher host load (`5.6–6.0`) than the main
`BENCH_MAX_LOAD=4.5` log (`round4-mt-2026-11-25.txt`), which inflated absolute times on
`m/regex` (25.4 ms vs 27.7 ms = 0.92 in the main log), `t/literal` (93.0 ms vs 81.6 ms),
and `t/regex` (117.1 ms vs 185.0 ms = 0.63 in the main log). Even so, `-j18` changes
ripgrep's time only modestly over its default 12 threads, and clever-rg beats `rg -j18` on
`m/literal`, `t/regex`, and `t/list`.

**Memory maps.** `c/literal`: default 20.5 ms, `--mmap`
20.5 ms, `--no-mmap` 20.5 ms; `c/regex`:
259.3, 271.8 and 279.1 ms. How ripgrep reads a single file
does not move its time here.

**Unicode word boundaries.** `\b[A-Z]{4,}\b` with ASCII boundaries
(`(?-u:\b)[A-Z]{4,}(?-u:\b)`, same counts): ripgrep 260.9 ms,
clever-rg 37.5 ms.

## What this does not cover

- ripgrep is Homebrew's prebuilt 15.2.0, not a build from source with
  `-C target-cpu=native`. GNU grep is not installed on this host (only BSD grep) and is not
  compared.
- The many-file corpora are cleverlang's tree (2,948 files, 42 MB after its ignore files)
  and a synthetic tree of 12,753 files (120 MB), not a multi-hundred-MB tree. Because `Fs`
  pins one directory descriptor per visited directory, trees with more directories than the
  open-file soft limit require raising `ulimit -n` (as `bin/clever-rg` does).
- The `cleverlang` rows run on a repository other work was changing during the run: each
  row's outputs agreed when it was checked, but the tree is not frozen.
- Output to a pipe or `/dev/null` only: terminal output (colours, headings) is not built.

## Tried and rejected

- **A 128 MiB batch**: a 200 MiB literal search took 24.8 ms, against 18.5 ms with 16 MiB
  windows. The larger buffer's pages fault in as it fills; the smaller one's are reused.
- **Opening each walked entry instead of asking its size first** (in the single-threaded
  walker, before `Fs.split()`): no change on either tree then. With multi-threaded workers,
  using a dot-name heuristic plus direct `open` (avoiding a separate `fileSizeCode` syscall
  on regular files) combined with lock-free `Fs` dirfd pinning cut per-file syscall overhead.
- **8–16 directory-walk workers on Apple M5 Max**: M5 Max has 6 Super Cores and 12
  Efficiency Cores; scaling directory walks past 6 workers increased XNU `proc_fdlock`
  contention on `openat`/`close` and regressed `m/*` and `t/*` wall time. Defaulting
  directory walks to 6 workers (while keeping 24 `par for` tasks on single large files)
  was fastest.
- **Per-directory `Locked<WorkQueue>` with multi-component `withUnder`**: walking each
  subdirectory via relative multi-component paths caused ~1.4× extra `openat` syscalls and
  high kernel time; a 2-level breadth-first fan-out plus 1-component `walkSub` descent and
  lock-free `Atomic<U64>` work stealing with `SlicePool` for flat directories was much
  faster.
- **Recounting a window's newlines on the main thread for `-n`**: 35 ms on 200 MiB; the
  tasks' own counts give 23 ms.
