#!/usr/bin/env python3
"""Unit checks of the rgcore exports (out/unit, built from tests/core/unit.c) against Python:
the component glob matcher against fnmatch (same `*`, `?`, `[..]`, `[!..]` within one
component), and newline counting, line starts and the next newline on random texts."""
import fnmatch, random, subprocess, sys

def main():
    unit = sys.argv[1] if len(sys.argv) > 1 else "out/unit"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20000
    random.seed(7)
    cases, exp = [], []
    def rpat():
        out = ""
        for _ in range(random.randint(0, 6)):
            r = random.random()
            if r < 0.15: out += "*"
            elif r < 0.25: out += "?"
            elif r < 0.35:
                neg = random.choice(["", "!"])
                inner = "".join(random.choice("abcx") for _ in range(random.randint(1, 3)))
                if random.random() < 0.3: inner = "a-c"
                out += "[" + neg + inner + "]"
            else: out += random.choice("abcx.")
        return out
    for _ in range(n):
        p = rpat(); t = "".join(random.choice("abcx.") for _ in range(random.randint(0, 7)))
        cases.append(f"g\t{p}\t{t}"); exp.append(1 if fnmatch.fnmatchcase(t, p) else 0)
    for _ in range(n // 6):
        t = "".join(random.choice("ab\n") for _ in range(random.randint(0, 300)))
        e = t.replace("\n", "\\n")
        cases.append(f"n\t{e}"); exp.append(t.count("\n"))
        p = random.randint(0, len(t))
        cases.append(f"s\t{e}\t{p}"); exp.append(t.rfind("\n", 0, p) + 1)
        q = t.find("\n", p)
        cases.append(f"x\t{e}\t{p}"); exp.append(len(t) if q < 0 else q)
    r = subprocess.run([unit], input="\n".join(cases) + "\n", capture_output=True, text=True)
    got = [int(x) for x in r.stdout.split()]
    bad = [(c, e, g) for c, e, g in zip(cases, exp, got) if e != g]
    if len(got) != len(cases): bad.append(("count", len(cases), len(got)))
    print(f"{len(cases)} unit cases: {len(bad)} differences")
    for b in bad[:8]: print("  ", b)
    return 1 if bad else 0

sys.exit(main())
