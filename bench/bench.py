#!/usr/bin/env python3
"""clever-rg against ripgrep: whole-process wall time, many separate launches.

    bench/bench.py CORPUS ROUNDS RUNS [ROW-PREFIX] > LOG      (run under tools/heavy.sh)
    (BENCH_MAX_LOAD, default 6: before each row, wait up to 10 minutes for the 1-minute load
    average to fall below it; the load seen is logged with the row)
    bench/bench.py --report LOG                               (BENCHMARKS.md tables)

Rows: bench/rows.tsv (name, where, args). `where` is `corpus` (the directory bench/corpus.py
wrote), `tree` (its synthetic tree) or `cleverlang` (that repository). Before a row is timed
its outputs are compared: clever-rg's against `rg --sort path` (ripgrep's default order
depends on its threads), byte for byte; a row whose outputs differ is reported and not
timed. Then ROUNDS rounds, each running both engines RUNS times (separate launches, stdout
to /dev/null, stdin /dev/null), the order of the engines alternating between rounds.

Raw lines: row, engine, round, run, seconds. The report gives each engine's median and
minimum over all launches, the spread (p90 / p10), the ratio of medians and the number of
rounds clever-rg was faster (paired by round, each round's median), and flags a bimodal
engine (its slowest launch over 1.5 x its fastest).
"""
import os
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CRG = os.path.join(ROOT, "out", "clever-rg")


def rows(prefix):
    for line in open(os.path.join(ROOT, "bench", "rows.tsv")):
        if not line.strip() or line.startswith("#"):
            continue
        name, where, args = line.rstrip("\n").split("\t")
        if prefix and not name.startswith(prefix):
            continue
        yield name, where, args.split(" ")


def place(where, corpus):
    if where == "corpus":
        return corpus
    if where == "tree":
        return os.path.join(corpus, "tree")
    return os.path.realpath(os.path.join(ROOT, "..", "cleverlang"))


def cmd(engine, args):
    if engine == "rg":
        return ["rg"] + args
    if engine == "rg-sorted":
        return ["rg", "--sort", "path"] + args
    return [CRG] + args


def env_for(engine, cwd):
    e = dict(os.environ)
    if engine.startswith("clever"):
        e["CLEVER_ROOT"] = "/"
        e["PWD"] = cwd
    return e


def once(engine, args, cwd, capture=False):
    t0 = time.perf_counter()
    r = subprocess.run(cmd(engine, args), cwd=cwd, env=env_for(engine, cwd), stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE if capture else subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - t0, r.returncode, (r.stdout if capture else None)


def bench(corpus, rounds, runs, prefix):
    print(f"# host: {subprocess.run(['sysctl', '-n', 'machdep.cpu.brand_string'], capture_output=True, text=True).stdout.strip()}, "
          f"{os.cpu_count()} cores")
    print(f"# {subprocess.run(['rg', '--version'], capture_output=True, text=True).stdout.splitlines()[0]}")
    git = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    tree = subprocess.run(["git", "rev-parse", "--short", "HEAD:src"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src", "core"], cwd=ROOT).returncode != 0
    print(f"# clever-rg: {git}, src tree {tree}{' (modified)' if dirty else ''}")
    print(f"# load before: {os.getloadavg()}")
    for name, where, args in rows(prefix):
        cwd = place(where, corpus)
        _, rc1, o1 = once("rg-sorted", args, cwd, True)
        _, rc2, o2 = once("clever-rg", args, cwd, True)
        if rc1 != rc2 or o1 != o2:
            print(f"# {name}: outputs differ (rg exit {rc1}, {len(o1)} bytes; clever-rg exit {rc2}, {len(o2)} bytes): not timed")
            sys.stdout.flush()
            continue
        waited = 0
        limit = float(os.environ.get("BENCH_MAX_LOAD", "6"))
        while os.getloadavg()[0] >= limit and waited < 600:
            time.sleep(5)
            waited += 5
        print(f"# {name}: outputs agree ({len(o1)} bytes, exit {rc1}); load {os.getloadavg()[0]:.1f}" + (f" after waiting {waited} s" if waited else ""))
        for r in range(rounds):
            order = ["rg", "clever-rg"] if r % 2 == 0 else ["clever-rg", "rg"]
            for eng in order:
                for k in range(runs):
                    t, _, _ = once(eng, args, cwd)
                    print(f"{name}\t{eng}\t{r}\t{k}\t{t:.6f}")
        sys.stdout.flush()
    print(f"# load after: {os.getloadavg()}")


def fmt(s):
    return f"{s * 1000:.1f} ms" if s < 10 else f"{s:.2f} s"


def report(log):
    data, order, notes = {}, [], {}
    for line in open(log):
        if line.startswith("#"):
            if ": outputs" in line:
                n = line[2:].split(":")[0]
                notes[n] = line.strip()[2:]
            continue
        name, eng, r, k, t = line.rstrip("\n").split("\t")
        if name not in data:
            data[name] = {}
            order.append(name)
        data[name].setdefault(eng, {}).setdefault(int(r), []).append(float(t))
    print("| row | ripgrep median (min) | clever-rg median (min) | ratio | rounds won | spread rg / clever-rg | |")
    print("|---|---:|---:|---|---|---|---|")
    w = t = l = 0
    for name in order:
        d = data[name]
        a = [x for v in d["rg"].values() for x in v]
        b = [x for v in d["clever-rg"].values() for x in v]
        ma, mb = statistics.median(a), statistics.median(b)
        ratio = mb / ma
        won = sum(1 for r in d["rg"] if r in d["clever-rg"] and statistics.median(d["clever-rg"][r]) < statistics.median(d["rg"][r]))
        nr = len(d["rg"])
        def spread(x):
            q = statistics.quantiles(x, n=10) if len(x) >= 10 else [min(x)] * 8 + [max(x)]
            return q[-1] / q[0]
        flag = []
        if max(a) > 1.5 * min(a):
            flag.append("rg bimodal?")
        if max(b) > 1.5 * min(b):
            flag.append("clever-rg bimodal?")
        verdict = "win" if ratio < 0.95 else ("loss" if ratio > 1.05 else "tie")
        w += verdict == "win"; t += verdict == "tie"; l += verdict == "loss"
        print(f"| {name} | {fmt(ma)} ({fmt(min(a))}) | {fmt(mb)} ({fmt(min(b))}) | **{ratio:.2f}** ({verdict}) | "
              f"{won}/{nr} | {spread(a):.2f} / {spread(b):.2f} | {', '.join(flag)} |")
    for n in notes:
        if "differ" in notes[n]:
            print(f"\n{notes[n]}")
    print(f"\n{w} wins, {t} ties, {l} losses (ratio of medians below 0.95, within 5%, above 1.05).")


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        report(sys.argv[2])
    else:
        bench(os.path.realpath(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else "")
