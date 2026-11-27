#!/usr/bin/env python3
"""Differential test: clever-rg against ripgrep, output and exit status byte for byte.

ripgrep runs with `--sort path` (its default order depends on its threads; clever-rg's is
always byte order of names, depth first); clever-rg with CLEVER_ROOT=/ and the same working
directory, so both see the same parent ignore files and the global excludes file.

    tests/diff.py [--quick] [--bin out/clever-rg] [--cleverlang DIR] [--corpus DIR]

Targets: the cleverlang tree (a git repository with .gitignore files), Unicode corpora
(clever-regex's bench corpora, read only), and generated fixture trees in the system's temporary directory:
random ignore files (anchored and unanchored globs, `**`, negation, directory-only rules,
classes, escapes, comments), .ignore and .rgignore, hidden files, binary files, trees with
and without a .git. Prints each difference (command, then both outputs' first lines);
exit 1 when there is one.
"""
import hashlib
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def arg(name, default):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


QUICK = "--quick" in sys.argv
BIN = os.path.abspath(arg("--bin", os.path.join(ROOT, "out", "clever-rg")))
CLEVERLANG = os.path.realpath(arg("--cleverlang", os.path.join(ROOT, "..", "cleverlang")))
CORPUS = os.path.realpath(arg("--corpus", os.path.join(ROOT, "..", "clever-regex", "out", "bench3", "corpus")))
# outside any git repository, so no parent ignore file applies
FIX = os.path.join(os.path.realpath(tempfile.gettempdir()), "clever-rg-fixtures")

stats = {"cases": 0, "diffs": 0}


def run(cmd, cwd, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, env=e, timeout=600, stdin=subprocess.DEVNULL)
    return r.returncode, r.stdout


def check(args, cwd, label=""):
    stats["cases"] += 1
    rc1, o1 = run(["rg", "--sort", "path"] + args, cwd)
    rc2, o2 = run([BIN] + args, cwd, {"CLEVER_ROOT": "/", "PWD": cwd})
    if rc1 == rc2 and o1 == o2:
        return True
    stats["diffs"] += 1
    if stats["diffs"] <= 30:
        print(f"DIFF {label} cwd={cwd} args={args!r}: exit rg {rc1} clever-rg {rc2}, "
              f"{len(o1)} vs {len(o2)} bytes")
        l1, l2 = o1.split(b"\n"), o2.split(b"\n")
        for k in range(min(len(l1), len(l2)) + 1):
            a = l1[k] if k < len(l1) else None
            b = l2[k] if k < len(l2) else None
            if a != b:
                print(f"  line {k + 1}:\n    rg:        {a!r}\n    clever-rg: {b!r}")
                break
    return False


# ---------------------------------------------------------------- the cleverlang tree

PATTERNS = [
    "theorem", "fun ", "TODO", "Sherlock", "zqxjzqxj", "def", "unsafe", "@noabort",
    "(?i)lemma", "theorem|lemma|example", "\\bpar\\b", "[A-Z][a-z]+[0-9]{2,}", "\\d{4}-\\d{2}-\\d{2}",
    "^\\s*$", "\\s+$", "^#+ ", "[^a-z]{8,}", "\\W\\W\\W", "\\b[A-Z]{4,}\\b", "x$", "^import",
    "→|←|∀|∃", "\\p{Greek}", "[α-ω]+", "\\p{Emoji_Presentation}", "(?i)ΣΙΓΜΑ|σίγμα",
    "a.b", "\\.clvr\\b", "fun\\s+\\w+\\(", "(\\w+)::(\\w+)", "\\$\\{", "^}$", "[[:upper:]]{3}",
]
OPTS = [[], ["-n"], ["-c"], ["-l"], ["-i"], ["-w"], ["-F"], ["-n", "-i"], ["-c", "-w"], ["-l", "-i"],
        ["--hidden", "-c"], ["--no-ignore", "-l"], ["-n", "-w"]]


def cleverlang_cases():
    pats = PATTERNS[:12] if QUICK else PATTERNS
    opts = OPTS[:6] if QUICK else OPTS
    for p in pats:
        for o in opts:
            # broad patterns: counts and lists only (their line output is the whole tree)
            if p in ("^\\s*$", "\\s+$", "[^a-z]{8,}", "\\W\\W\\W", "x$", "^}$") and o in ([], ["-n"], ["-i"], ["-w"], ["-F"], ["-n", "-i"], ["-n", "-w"]):
                o = ["-c"] + o
            check(o + ["--", p], CLEVERLANG, "cleverlang")
    # subdirectories as search roots (parent .gitignore files apply), explicit files
    for sub in ["docs", "lib/std", "runtime", "Clever/Prelude"]:
        for p in ["theorem", "fun", "(?i)todo"]:
            check(["-n", p, sub], CLEVERLANG, "subdir")
            check(["-c", p, sub + "/"], CLEVERLANG, "subdir/")
    check(["-n", "Fs", "runtime/clever_io.c", "lib/std/io.clvr"], CLEVERLANG, "files")
    check(["fsFail", "lib/std/io.clvr"], CLEVERLANG, "one file")
    # the subdirectory as working directory: parent ignore files above it
    check(["-l", "theorem"], os.path.join(CLEVERLANG, "docs"), "cwd=docs")
    check(["-c", "fun", "."], os.path.join(CLEVERLANG, "lib"), "cwd=lib .")


# ---------------------------------------------------------------- Unicode corpora

UPATS = ["Шерлок", "(?i)шерлок", "福尔摩斯", "Μοριάρτι", "(?i)σίσυφος", "\\b\\w+ость\\b", "\\p{Han}{3}",
         "\\p{Greek}+\\s\\p{Greek}+", "\\d{4}-\\d{2}-\\d{2}", "[\\w.%+-]+@[\\w.-]+\\.\\w{2,}",
         "\\p{Emoji_Presentation}", "(?i)holmes|watson", "^\\p{Lu}", "\\b\\p{Lu}\\w+\\b$", "ё", "\\W{3}"]


def unicode_cases():
    if not os.path.isdir(CORPUS):
        print(f"(no Unicode corpus at {CORPUS}: skipped)")
        return
    files = [f for f in ("uni", "ru", "zh") if os.path.exists(os.path.join(CORPUS, f))]
    for p in (UPATS[:6] if QUICK else UPATS):
        for o in ([["-c"], ["-n"], ["-c", "-i"], ["-c", "-w"]] if not QUICK else [["-c"], ["-n"]]):
            if o == ["-n"] and p in ("\\W{3}",):
                o = ["-c"]
            check(o + ["--", p] + files, CORPUS, "unicode")


# ---------------------------------------------------------------- fixtures

IGNORE_POOL = [
    "*.log", "build/", "/root.txt", "**/gen", "a/**/b", "!keep.log", "doc/*.md", "?x.txt", "[ab]*.c",
    "# a comment", "\\#hash.txt", "trailing.txt   ", "dir/", "**/*.tmp", "sub/**", "!sub/keep",
    "*.o", "!important.o", "/top/", "deep/x/*", "[!a]*.h", "*~", "x[0-9].dat", "nested/", "**/cache/**",
    "!/build/keep.txt", "*.c", "!b*.c", "foo*", "*bar", "a/b", "/a", "z", "*/q.txt", "\\!bang.txt",
]
NAMES = ["a", "b", "x", "sub", "doc", "build", "gen", "deep", "top", "nested", "cache", "keep", "q"]
FILES = ["root.txt", "f.log", "keep.log", "x.txt", "ax.txt", "a.c", "b.c", "c.c", "h.h", "a.h", "n.md",
         "t.tmp", "o.o", "important.o", "x1.dat", "y~", "#hash.txt", "trailing.txt", "foo1", "1bar",
         "q.txt", "z", "!bang.txt", "plain.rs", "Ünïcode.txt", "space name.txt"]


def make_fixture(n, rnd):
    d = os.path.join(FIX, f"t{n}")
    os.makedirs(d)
    if rnd.random() < 0.8:
        os.makedirs(os.path.join(d, ".git", "info"))
        if rnd.random() < 0.3:
            open(os.path.join(d, ".git", "info", "exclude"), "w").write(rnd.choice(IGNORE_POOL) + "\n")
    dirs = [d]
    for _ in range(rnd.randint(2, 9)):
        parent = rnd.choice(dirs)
        if parent.count(os.sep) - d.count(os.sep) >= 4:
            continue
        sub = os.path.join(parent, rnd.choice(NAMES + [".hid"]))
        os.makedirs(sub, exist_ok=True)
        if sub not in dirs:
            dirs.append(sub)
    for dd in dirs:
        for _ in range(rnd.randint(1, 5)):
            name = rnd.choice(FILES + [".hidden.txt"])
            lines = []
            for k in range(rnd.randint(0, 6)):
                lines.append(rnd.choice(["foo bar", "nothing here", "FOO", "a foo_b", "foo", "", "baz foo qux", "Шерлок foo"]))
            body = "\n".join(lines) + ("\n" if rnd.random() < 0.8 else "")
            data = body.encode()
            if rnd.random() < 0.07:
                data = b"foo\x00binary\nfoo\n"
            open(os.path.join(dd, name), "wb").write(data)
        for ig in (".gitignore", ".ignore", ".rgignore"):
            if rnd.random() < (0.5 if ig == ".gitignore" else 0.15):
                rules = [rnd.choice(IGNORE_POOL) for _ in range(rnd.randint(1, 5))]
                open(os.path.join(dd, ig), "w").write("\n".join(rules) + "\n")
    return d


def fixture_cases():
    rnd = random.Random(20261124)
    shutil.rmtree(FIX, ignore_errors=True)
    os.makedirs(FIX)
    n = 40 if QUICK else 300
    for k in range(n):
        d = make_fixture(k, rnd)
        for o in (["-l"], ["-c"], ["-n"], ["--hidden", "-l"], ["--no-ignore", "-c"], ["-i", "-l"], ["-w", "-c"]):
            check(o + ["foo"], d, f"fixture t{k}")
        check(["-l", "foo", "."], d, f"fixture t{k} .")
        # an explicit binary file
        bins = [os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs
                if b"\x00" in open(os.path.join(r, f), "rb").read()]
        for b in bins[:1]:
            check(["foo", b], d, "named binary")
            check(["-c", "foo", b], d, "named binary -c")


# ---------------------------------------------------------------- generated patterns

TOKENS = ["fun", "the", "orem", "e", "s", "x", "a", "_", "(", ")", "\\(", "\\.", ".", "\\w+", "\\s+", "\\s*", "\\d", "[a-z]+",
          "[A-Z]", "[^ ]", "?", "*", "+", "{2}", "{1,3}", "{0,2}", "|", "(?:", "(?i)", "\\b", "^", "$", "Ш", "λ", "→", "[tf]", "-", ":",
          "let", "val ", " ", "::", "\\p{L}", "\\x41", "{", "}", "\\{",
          # constructs the inner-literal extraction must not misread
          "[[:alpha:]]", "[a[bc]]", "\\<", "\\>", "\\pL", "\\PL", "(?s)", "(?-m)", "(?s-m:", "\\A", "\\z",
          "[^\\x01]+", ".*", "\\\\n", "\\t", "\\u0041", "[\\]x]", "\\x0a", "[\\na]"]


def gen_pattern(r):
    out, depth = "", 0
    for _ in range(r.randint(1, 7)):
        t = r.choice(TOKENS)
        if t in ("(", "(?:"):
            depth += 1
        if t == ")":
            if depth == 0:
                continue
            depth -= 1
        out += t
    return out + ")" * depth


def pattern_cases():
    r = random.Random(424242)
    roots = [os.path.join(CLEVERLANG, "lib", "std"), os.path.join(CLEVERLANG, "docs")]
    n = 60 if QUICK else 400
    for k in range(n):
        p = gen_pattern(r)
        for o in (["-c"], ["-n"]):
            check(o + ["--", p] + [os.path.relpath(x, CLEVERLANG) for x in roots], CLEVERLANG, "generated")


# ---------------------------------------------------------------- one big file

def big_cases():
    """A 20 MB file of short lines: patterns that match across lines (searched line by line
    after the first crossing; each must finish within 30 s, where a rescan of the rest of
    the range per line was quadratic), per-line patterns, and -j1 -n with more matching
    lines than a task's record space (the main thread finishes the range)."""
    d = os.path.join(FIX, "big")
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, "lines.txt")
    if not os.path.exists(f):
        r = random.Random(99)
        words = ["fun", "theorem", "x", "let", "val", "e", "lemma", "Шерлок", "ab", "foo"]
        with open(f, "w") as o:
            total = 0
            while total < 20 * 1024 * 1024:
                line = " ".join(r.choice(words) for _ in range(r.randint(0, 6))) + "\n"
                o.write(line)
                total += len(line.encode())
    for o in (["-c", "[^\\x01]+"], ["-c", "(?s)e.*e"], ["-j1", "-c", "\\s+$"], ["-c", "\\W+x"], ["-n", "(?s)lemma.foo"],
              ["-c", "\\Atheorem"], ["-c", "(?-m)foo$"], ["-c", "(?s-m:^x)"], ["-j1", "-n", "e"], ["-j2", "-n", "fun|x"]):
        t0 = time.time()
        check(o + ["lines.txt"], d, "big")
        if time.time() - t0 > 30:
            stats["diffs"] += 1
            print(f"SLOW big {o}: {time.time() - t0:.1f} s")


# ---------------------------------------------------------------- errors, long lines

def error_cases():
    """Errors, which ripgrep reports with exit status 2 even after a match: a walked file and
    a directory that cannot be opened, a missing path beside a real one, a regex with a
    newline literal (raw, `\n`, numbered, or a class of it alone; a class with other members
    is allowed). And a line longer than the 16 MiB window (40 MB, matches in several of its
    16 MiB pieces), which must stay one line."""
    d = os.path.join(FIX, "errors")
    w = os.path.join(d, "w")
    for sub in ("locked", "empty"):
        os.makedirs(os.path.join(w, sub), exist_ok=True)
    locked, secret = os.path.join(w, "locked"), os.path.join(w, "secret.txt")
    for f in (locked, secret):
        if os.path.exists(f):
            os.chmod(f, 0o755)
    for f, t in (("ok.txt", "foo\n"), ("secret.txt", "foo\n"), ("locked/in.txt", "foo\n")):
        open(os.path.join(w, f), "w").write(t)
    # symbolic links the walk skips (as ripgrep's): to a file, to a directory, dangling
    for name, target in (("link.txt", "ok.txt"), ("linkdir", "empty"), ("dangling.txt", "nowhere.txt")):
        if not os.path.lexists(os.path.join(w, name)):
            os.symlink(target, os.path.join(w, name))
    open(os.path.join(d, "nl.txt"), "w").write("a\nb\nab\nanb\n")
    long = os.path.join(d, "long.txt")
    if not os.path.exists(long):
        line = bytearray(b"x" * (40 * 1024 * 1024))
        for off in (100, 17 * 1024 * 1024, 33 * 1024 * 1024 + 5):
            line[off:off + 3] = b"foo"
        open(long, "wb").write(b"foo before\n" + bytes(line) + b"\nfoo after\n")
    os.chmod(secret, 0)
    os.chmod(locked, 0)
    try:
        for o in (["-c", "foo", "w"], ["foo", "w"], ["-l", "foo", "w"], ["-c", "foo", "w/ok.txt", "missing.txt"],
                  ["-c", "foo", "w/secret.txt"], ["-c", "foo", "w/empty"], ["-c", "zzz", "w"], ["-c", "foo", "w/dangling.txt"],
                  ["-l", "--hidden", "--no-ignore", "foo", "w"],
                  ["-c", "foo", "long.txt"], ["-n", "foo", "long.txt"], ["-c", "x{3}foo", "long.txt"], ["-l", "foo", "long.txt"],
                  ["-c", "after", "long.txt"], ["-j1", "-c", "o\\b", "long.txt"]):
            check(o, d, "errors")
        for pat in ("a\\x0ab", "a\\u000Ab", "a\\x{A}b", "a\\U0000000ab", "[\\x0a]", "(?u:\\x0a)", "a\\nb", "[\\na]b",
                    "\\\\n", "[^\\n]", "[]\\n]", "[\\n[a]]", "\\\\x0a"):
            check(["-c", "--", pat, "nl.txt"], d, "errors")
    finally:
        os.chmod(secret, 0o644)
        os.chmod(locked, 0o755)


def main():
    if not os.path.exists(BIN):
        print(f"no binary at {BIN}")
        return 2
    fixture_cases()
    big_cases()
    error_cases()
    pattern_cases()
    unicode_cases()
    cleverlang_cases()
    print(f"{stats['cases']} cases: {stats['diffs']} differences")
    return 1 if stats["diffs"] else 0


if __name__ == "__main__":
    sys.exit(main())
