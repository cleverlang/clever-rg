#!/usr/bin/env python3
"""Checks of three statements about ripgrep in BENCHMARKS.md.

    bench/claims.py CORPUS CLEVERLANG CRG ROUNDS RUNS > LOG      (under tools/heavy.sh)

1. Threads: ripgrep's default (12 here, by `rg --debug`) against `-j18` on the many-file rows.
2. Memory maps: ripgrep's default, `--mmap` and `--no-mmap` on one 200 MiB file.
3. Unicode word boundary: `\\b[A-Z]{4,}\\b` against `(?-u:\\b)[A-Z]{4,}(?-u:\\b)` in both engines.

Each variant's outputs are compared with the reference (rg --sort path) first. Rounds alternate
the variants' order; the result is each variant's median and minimum over all launches."""
import os
import statistics
import subprocess
import sys
import time

corpus, cleverlang, crg, rounds, runs = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
tree = os.path.join(corpus, "tree")

groups = []
for name, cwd, args in (("m/literal", cleverlang, ["-c", "theorem"]), ("m/regex", cleverlang, ["-c", "[A-Z][a-z]+[0-9]{2,}"]),
                        ("t/literal", tree, ["-c", "theorem"]), ("t/regex", tree, ["-c", "\\b[A-Z]{4,}\\b"]), ("t/list", tree, ["-l", "fun"])):
    groups.append((name, cwd, [("rg", ["rg"] + args), ("rg -j18", ["rg", "-j18"] + args), ("clever-rg", [crg] + args)]))
groups.append(("c/literal mmap", corpus, [("rg", ["rg", "-c", "theorem", "code.txt"]),
                                          ("rg --mmap", ["rg", "--mmap", "-c", "theorem", "code.txt"]),
                                          ("rg --no-mmap", ["rg", "--no-mmap", "-c", "theorem", "code.txt"])]))
groups.append(("c/regex mmap", corpus, [("rg", ["rg", "-c", "[A-Z][a-z]+[0-9]{2,}", "code.txt"]),
                                        ("rg --mmap", ["rg", "--mmap", "-c", "[A-Z][a-z]+[0-9]{2,}", "code.txt"]),
                                        ("rg --no-mmap", ["rg", "--no-mmap", "-c", "[A-Z][a-z]+[0-9]{2,}", "code.txt"])]))
ascii_b = "(?-u:\\b)[A-Z]{4,}(?-u:\\b)"
groups.append(("c/upper-word ascii", corpus, [("rg", ["rg", "-c", ascii_b, "code.txt"]), ("clever-rg", [crg, "-c", ascii_b, "code.txt"])]))


def once(cmd, cwd, capture=False):
    env = dict(os.environ, CLEVER_ROOT="/", PWD=cwd) if cmd[0] == crg else None
    t0 = time.perf_counter()
    r = subprocess.run(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE if capture else subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return time.perf_counter() - t0, r.returncode, r.stdout


print(f"# load before: {os.getloadavg()}")
for name, cwd, variants in groups:
    ref = subprocess.run(["rg", "--sort", "path"] + variants[0][1][1:], cwd=cwd, capture_output=True, stdin=subprocess.DEVNULL)
    ok = True
    for label, cmd in variants:
        _, rc, out = once(cmd, cwd, True)
        if label.startswith("clever-rg"):
            same = rc == ref.returncode and out == ref.stdout
        else:
            same = rc == ref.returncode and sorted(out.split(b"\n")) == sorted(ref.stdout.split(b"\n"))
        if not same:
            ok = False
            print(f"# {name}: {label} disagrees with rg --sort path")
    waited = 0
    while os.getloadavg()[0] >= 6 and waited < 600:
        time.sleep(5)
        waited += 5
    print(f"# {name}: outputs {'agree' if ok else 'DIFFER'}; load {os.getloadavg()[0]:.1f}" + (f" after waiting {waited} s" if waited else ""))
    times = {label: [] for label, _ in variants}
    for r in range(rounds):
        order = variants if r % 2 == 0 else list(reversed(variants))
        for label, cmd in order:
            for _ in range(runs):
                times[label].append(once(cmd, cwd)[0])
    base = statistics.median(times[variants[0][0]])
    for label, _ in variants:
        t = times[label]
        print(f"{name}\t{label}\tmedian {statistics.median(t) * 1000:.1f} ms\tmin {min(t) * 1000:.1f} ms\t"
              f"x{statistics.median(t) / base:.2f} of {variants[0][0]}")
    sys.stdout.flush()
print(f"# load after: {os.getloadavg()}")
