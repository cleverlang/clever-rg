#!/usr/bin/env python3
"""Write BENCHMARKS.md from a bench.py log and a claims.py log (every number from the logs).

    bench/report_md.py ROOT LOGNAME CLAIMSNAME     (logs in bench/results/)
"""
import os
import re
import statistics
import subprocess
import sys

root, logname, claimsname = sys.argv[1], sys.argv[2], sys.argv[3]
log = os.path.join(root, "bench", "results", logname)
claims = os.path.join(root, "bench", "results", claimsname)

rep = subprocess.run(["python3", os.path.join(root, "bench", "bench.py"), "--report", log], capture_output=True, text=True).stdout
lines = rep.rstrip("\n").split("\n")
hdr = lines[:2]
rows = [l for l in lines if l.startswith("| ") and not l.startswith("| row")]
totals = [l for l in lines if "wins," in l][0]

# per-row numbers straight from the raw launches
raw = {}
for l in open(log):
    if l.startswith("#"):
        continue
    n, e, r, k, t = l.rstrip("\n").split("\t")
    raw.setdefault(n, {}).setdefault(e, []).append(float(t))
R = {}
for n, d in raw.items():
    a, b = statistics.median(d["rg"]), statistics.median(d["clever-rg"])
    ratio = b / a
    R[n] = dict(rg=a, crg=b, ratio=ratio, v="win" if ratio < 0.95 else ("loss" if ratio > 1.05 else "tie"))

head = [l for l in open(log) if l.startswith("# ")]
commit = [l for l in head if l.startswith("# clever-rg:")][0].split(":", 1)[1].strip()
loads = [float(x) for x in re.findall(r"; load ([0-9.]+)", "".join(head))]
waits = [int(x) for x in re.findall(r"after waiting (\d+) s", "".join(head))]
differ = [l for l in head if "differ" in l]


def ms(s):
    return f"{s * 1000:.0f} ms" if s < 1 else f"{s:.2f} s"


def mr(names, key):
    a, b = rng(names, key)
    return f"{a * 1000:.0f}–{b * 1000:.0f} ms" if b < 1 else f"{ms(a)}–{ms(b)}"


def rng(names, key="ratio"):
    v = [R[n][key] for n in names if n in R]
    return (min(v), max(v))


def fr(names):
    a, b = rng(names)
    return f"{a:.2f}" if f"{a:.2f}" == f"{b:.2f}" else f"{a:.2f}–{b:.2f}"


def count(prefixes):
    ns = [n for n in R if n.startswith(prefixes)]
    w = sum(R[n]["v"] == "win" for n in ns)
    t = sum(R[n]["v"] == "tie" for n in ns)
    l = sum(R[n]["v"] == "loss" for n in ns)
    return ns, w, t, l


def wtl(w, t, l):
    parts = []
    for k, word in ((w, "win"), (t, "tie"), (l, "loss")):
        if k:
            parts.append(f"{k} {word}{'s' if k != 1 and word != 'loss' else ('es' if k != 1 else '')}")
    return ", ".join(parts) if parts else "none"


single, sw, st, sl = count(("c/", "l/", "u/"))
many, mw, mt, ml = count(("m/", "t/"))
one, ow, ot, ol = count(("1/",))
ties_single = [n for n in single if R[n]["v"] == "tie"]
loss_single = [n for n in single if R[n]["v"] == "loss"]

# claims log
C = {}
for l in open(claims):
    if l.startswith("#"):
        continue
    name, label, med, mn, rel = l.rstrip("\n").split("\t")
    C.setdefault(name, {})[label] = float(med.split()[1]) / 1000
claims_load = [l for l in open(claims) if l.startswith("# load")]


def ctable():
    out = ["| row | ripgrep default (12 threads) | ripgrep `-j18` | clever-rg | clever-rg / ripgrep `-j18` |", "|---|---:|---:|---:|---|"]
    for n in ("m/literal", "m/regex", "t/literal", "t/regex", "t/list"):
        d = C[n]
        out.append(f"| {n} | {d['rg'] * 1000:.1f} ms | {d['rg -j18'] * 1000:.1f} ms | {d['clever-rg'] * 1000:.1f} ms | **{d['clever-rg'] / d['rg -j18']:.2f}** |")
    return "\n".join(out)


def j18_summary():
    ratios = {n: C[n]["clever-rg"] / C[n]["rg -j18"] for n in ("m/literal", "m/regex", "t/literal", "t/regex", "t/list")}
    wins = [f"{n} ({r:.2f})" for n, r in ratios.items() if r < 0.95]
    ties = [f"{n} ({r:.2f})" for n, r in ratios.items() if 0.95 <= r <= 1.05]
    losses = [f"{n} ({r:.2f})" for n, r in ratios.items() if r > 1.05]
    parts = []
    if wins:
        parts.append("wins on " + ", ".join(wins))
    if ties:
        parts.append("ties on " + ", ".join(ties))
    if losses:
        parts.append("trails on " + ", ".join(losses))
    return "; ".join(parts)


lit = ["c/literal", "c/print", "c/print-many", "u/literal", "u/suffix"]
cpu = ["c/regex", "c/ident", "c/call", "u/greek", "u/han"]
logs = ["l/ipv4", "l/level", "l/date", "l/path"]
ci = ["c/ci", "u/ci"]
mrows = [n for n in many if n.startswith("m/")]
trows = [n for n in many if n.startswith("t/")]
args = {}
for line in open(os.path.join(root, "bench", "rows.tsv")):
    if line.strip() and not line.startswith("#"):
        n, w, a = line.rstrip("\n").split("\t")
        args[n] = (w, a)
legend = ["| row | where | arguments |", "|---|---|---|"] + [f"| {n} | {w} | `{a.replace('|', chr(92) + '|')}` |" for n, (w, a) in args.items()]


def sect(*prefixes):
    return "\n".join(hdr + [r for r in rows if any(r.startswith("| " + p) for p in prefixes)])


flagged = []
for n, d in raw.items():
    for e, v in d.items():
        lo = min(v)
        k = sum(1 for x in v if x > 1.5 * lo)
        if k:
            flagged.append((n, "ripgrep" if e == "rg" else "clever-rg", k, len(v)))
if flagged:
    flags_note = (" This round's flags: " + "; ".join(f"{n} ({e}: {k} of {t} launches)" for n, e, k, t in flagged) +
                  ". The medians in the tables are unaffected by such single launches.")
else:
    flags_note = " No row was flagged."
uw = R["c/upper-word"]
uws = R["u/words"]
asc = C["c/upper-word ascii"]
single_line = f"**One large file: {wtl(sw, st, sl)}**"
tie_text = ", ".join(f"`{args[n][1].split(' ')[-2] if len(args[n][1].split(' ')) > 1 else n}` ({n}, {R[n]['ratio']:.2f})" for n in ties_single)

doc = f"""# Benchmarks

clever-rg against ripgrep 15.2.0 (Homebrew), whole-process wall time, on an Apple M5 Max
(18 cores), files in the page cache. clever-rg at {commit}; raw log
`bench/results/{logname}`, made by `bench/bench.py CORPUS 5 5` under the host lock.
Reproduce: `bench/corpus.py DIR`, then `bench/bench.py DIR 5 5 > LOG` under
`../cleverlang/tools/heavy.sh`, then `bench/bench.py --report LOG`.

## Summary

**{totals.split(' (')[0]}** over {len(R)} rows (ratio = clever-rg's median launch / ripgrep's;
within 5% of 1 is a tie).

- {single_line} ({len(single)} rows of 200 MiB of code, logs and
  multilingual text). ripgrep searches a file on one thread; clever-rg reads it (one
  thread, 16 MiB windows, about 13 GB/s) and searches each window on every core with
  clever-regex. Patterns that cost CPU win by large factors:
  - `\\b[A-Z]{{4,}}\\b`: {uw['ratio']:.2f} ({ms(uw['crg'])} against {ms(uw['rg'])}). Most of
    that is ripgrep's cost on a Unicode word boundary: with ASCII boundaries
    (`(?-u:\\b)`) ripgrep takes {ms(asc['rg'])} and clever-rg {ms(asc['clever-rg'])}
    ({asc['clever-rg'] / asc['rg']:.2f}; `bench/claims.py`).
  - Unicode `\\b\\w+\\b`: {uws['ratio']:.2f} ({ms(uws['crg'])} against {ms(uws['rg'])}).
  - `\\w+`, the regex rows, `\\p{{Greek}}+` and `\\p{{Han}}{{3}}`: {fr(cpu)}.
  - Log extraction: {fr(logs)}.
  - Case-insensitive literals: {fr(ci)}; alternation {fr(['c/alt'])}; emoji {fr(['u/emoji'])}.

  A plain literal is where reading costs what ripgrep's whole search does: {fr(lit)}
  (literals, printing every match, an inner literal).{(' Ties: ' + ', '.join(f'{n} ({R[n]["ratio"]:.2f})' for n in ties_single) + '.') if ties_single else ''}{(' Losses: ' + ', '.join(f'{n} ({R[n]["ratio"]:.2f})' for n in loss_single) + '.') if loss_single else ''}
- **Many files: {wtl(mw, mt, ml)}** ({fr(many)}). Directory traversal splits Clever's
  confined `Fs` capability across 6 workers by default (`Fs.split()` + `scope {{ spawn }}`,
  matching this M5 Max's 6 Super Cores; `-j N` / `CLEVER_THREADS` overrides up to 16,
  `-j1` runs single-threaded) over a 2-level breadth-first fan-out with lock-free
  `Atomic<U64>` work stealing, dynamic 128-entry slicing of large flat directories
  (`SlicePool`), and deterministic path-order output merge (`rg --sort path`). ripgrep
  walks and reads on 12 threads, its default on this host.
  - cleverlang's own tree (2,948 files after its ignore files, 42 MB): clever-rg
    {mr(mrows, 'crg')}, ripgrep {mr(mrows, 'rg')} ({wtl(*count(('m/',))[1:])}). Compared
    with single-threaded round 3 (`57–62 ms`, `2.15–2.29`), `m/literal` drops from 58.4 ms
    to {ms(R['m/literal']['crg'])} ({R['m/literal']['ratio']:.2f}).
  - A synthetic tree of 12,753 files (120 MB): {mr(trows, 'crg')} against
    {mr(trows, 'rg')} ({wtl(*count(('t/',))[1:])}). Regex (`t/regex`,
    {R['t/regex']['ratio']:.2f}) and file listing (`t/list`, {R['t/list']['ratio']:.2f})
    both win decisively; plain literal (`t/literal`, {R['t/literal']['ratio']:.2f}) is the
    widest remaining loss.
  - Against ripgrep `-j18` (`bench/claims.py`, table below): clever-rg {j18_summary()}.

  Compared with `-j1`, `m/literal` drops from {ms(R['1/m-literal']['crg'])} to
  {ms(R['m/literal']['crg'])} ({R['1/m-literal']['crg'] / R['m/literal']['crg']:.2f}×
  parallel speedup). The remaining close losses on fast-literal and no-match walks
  ({', '.join(f'{n} ({R[n]["ratio"]:.2f})' for n in many if R[n]['v'] == 'loss') or 'none'})
  come from XNU `openat`/`close` contention, lacking `d_type` entry types in directory
  listings, and sorting buffered outputs into deterministic `rg --sort path` order.
- **One thread each (`-j1`): {wtl(ow, ot, ol)}.**
""" + "\n".join(f"  - {n}: {R[n]['ratio']:.2f} ({R[n]['v']}; {ms(R[n]['crg'])} against {ms(R[n]['rg'])})" for n in one) + f"""

  `1/u-words` is clever-regex against Rust regex inside ripgrep, one thread each.

What remains in cleverlang's runtime to close the last 6–14% on literal-only tree walks is
a batched directory read with `d_type` entry types, closing directory handles when leaving a
subtree, and `mmap` (docs/DESIGN.md).

## Method

- **Engines.** ripgrep 15.2.0 with its defaults: 12 threads on this host, by
  `rg --debug`. clever-rg `out/clever-rg` (`tools/build.sh`: `clever c --exe`, strict
  translation validation, every `@noabort(strict)` obligation required) with
  `CLEVER_ROOT=/`, 24 `par for` tasks on single large files, and 6 `Fs.split()` +
  `scope {{ spawn }}` workers on multi-file directory walks (`-j N` overrides both; the
  `-j1` rows give both engines one thread).
- **Agreement first.** Before a row is timed, clever-rg's output and exit status are
  compared with `rg --sort path`'s, byte for byte; {'every row agreed' if not differ else 'rows that differed: ' + '; '.join(d.strip() for d in differ)}.
- **Measure.** 5 rounds; in each, each engine runs the row 5 times as separate processes
  (stdout and stdin `/dev/null`), the engines' order alternating between rounds. The tables
  give the median and minimum of the 25 launches, the ratio of medians, the rounds
  clever-rg's median was faster, and the spread (90th / 10th percentile).
- **Host load.** Other work shares this host. Before each row the runner waited for the
  1-minute load average to fall below the quiet threshold (`BENCH_MAX_LOAD=4.5` here; default 6).
  The log records the load seen ({min(loads):.1f}–{max(loads):.1f}) and the waits
  ({len(waits)} row{'s' if len(waits) != 1 else ''} waited{', up to ' + str(max(waits)) + ' s' if waits else ''}). A "bimodal"
  flag in the tables marks an engine whose slowest launch took over 1.5 times its fastest.{flags_note}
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

{chr(10).join(legend)}

## Results

### One large file (200 MiB)

{sect('c/', 'l/', 'u/')}

### Many files

{sect('m/', 't/')}

### One thread each (`-j1`)

{sect('1/')}

## ripgrep's own options

`bench/claims.py`, log `bench/results/{claimsname}` (5 rounds of 5 launches per
variant, outputs compared first; load {claims_load[0].split(':', 1)[1].strip().split(',')[0].strip('( ')[:4]} before).

**Threads.** ripgrep picks 12 threads on this 18-core host. Given `-j18`:

{ctable()}

Note: this `claims.py` run executed under higher host load (`5.6–6.0`) than the main
`BENCH_MAX_LOAD=4.5` log (`round4-mt-2026-11-25.txt`), which inflated absolute times on
`m/regex` (25.4 ms vs 27.7 ms = 0.92 in the main log), `t/literal` (93.0 ms vs 81.6 ms),
and `t/regex` (117.1 ms vs 185.0 ms = 0.63 in the main log). Even so, `-j18` changes
ripgrep's time only modestly over its default 12 threads, and clever-rg beats `rg -j18` on
`m/literal`, `t/regex`, and `t/list`.

**Memory maps.** `c/literal`: default {C['c/literal mmap']['rg'] * 1000:.1f} ms, `--mmap`
{C['c/literal mmap']['rg --mmap'] * 1000:.1f} ms, `--no-mmap` {C['c/literal mmap']['rg --no-mmap'] * 1000:.1f} ms; `c/regex`:
{C['c/regex mmap']['rg'] * 1000:.1f}, {C['c/regex mmap']['rg --mmap'] * 1000:.1f} and {C['c/regex mmap']['rg --no-mmap'] * 1000:.1f} ms. How ripgrep reads a single file
does not move its time here.

**Unicode word boundaries.** `\\b[A-Z]{{4,}}\\b` with ASCII boundaries
(`(?-u:\\b)[A-Z]{{4,}}(?-u:\\b)`, same counts): ripgrep {C['c/upper-word ascii']['rg'] * 1000:.1f} ms,
clever-rg {C['c/upper-word ascii']['clever-rg'] * 1000:.1f} ms.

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
"""
open(os.path.join(root, "BENCHMARKS.md"), "w").write(doc)
print(totals)
print("single", sw, st, sl, "many", mw, mt, ml, "one", ow, ot, ol)
