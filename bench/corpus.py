#!/usr/bin/env python3
"""The benchmark corpora, written into OUT (outside any git repository, so that no parent
ignore file applies; ripgrep and clever-rg both honour those).

    bench/corpus.py OUT [CLEVERLANG] [CLEVER_REGEX_CORPUS]

  code.txt   ~200 MiB: cleverlang's text sources (.lean .clvr .md .c .py, NUL-free) in path
             order, concatenated and repeated until 200 MiB
  logs.txt   ~200 MiB: seeded synthetic web-server logs (IPs, dates, methods, paths, status
             codes, levels, messages)
  uni.txt    ~200 MiB: clever-regex's seeded multilingual corpus (bench/corpus.py there:
             synthetic sentences of real words in eight scripts) repeated
  tree/      a synthetic source tree: cleverlang's text sources copied 8 times over into
             nested directories (a .git and a .gitignore at its root ignoring *.tmp, which
             a tenth of the files are): 12,753 files, 120 MB

Prints one line per corpus with its SHA-256 (the benchmark log records them).
"""
import hashlib
import os
import random
import subprocess
import sys

MiB = 1024 * 1024


def sources(cleverlang):
    out = subprocess.run(["rg", "--files", "-g", "*.lean", "-g", "*.clvr", "-g", "*.md", "-g", "*.c", "-g", "*.py"],
                         cwd=cleverlang, capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.split()
    out.sort()
    files = []
    for f in out:
        b = open(os.path.join(cleverlang, f), "rb").read()
        if b"\0" not in b:
            files.append((f, b))
    return files


def repeat_to(path, parts, size):
    with open(path, "wb") as o:
        total = 0
        while total < size:
            for b in parts:
                o.write(b)
                total += len(b)
                if total >= size:
                    break


def logs(path, size, seed=11):
    r = random.Random(seed)
    methods = ["GET", "GET", "GET", "POST", "PUT", "DELETE"]
    paths = ["/", "/index.html", "/api/v1/users", "/api/v1/orders", "/static/app.js", "/login", "/search",
             "/api/v1/items", "/health", "/metrics", "/admin", "/favicon.ico"]
    levels = ["INFO"] * 12 + ["WARN"] * 3 + ["ERROR", "DEBUG", "DEBUG"]
    msgs = ["request served", "cache miss", "upstream timeout", "connection reset by peer", "user login",
            "permission denied", "slow query", "retrying", "rate limited", "config reloaded"]
    with open(path, "w") as o:
        total = 0
        while total < size:
            ip = f"{r.randint(1, 223)}.{r.randint(0, 255)}.{r.randint(0, 255)}.{r.randint(1, 254)}"
            d = f"2026-{r.randint(1, 12):02d}-{r.randint(1, 28):02d}T{r.randint(0, 23):02d}:{r.randint(0, 59):02d}:{r.randint(0, 59):02d}Z"
            line = (f"{d} {r.choice(levels)} {ip} \"{r.choice(methods)} {r.choice(paths)}?id={r.randint(1, 99999)} "
                    f"HTTP/1.1\" {r.choice([200, 200, 200, 201, 204, 301, 304, 400, 403, 404, 500, 503])} "
                    f"{r.randint(0, 99999)} {r.randint(1, 999)}ms {r.choice(msgs)}\n")
            o.write(line)
            total += len(line)


def tree(root, files, copies=8, seed=5):
    r = random.Random(seed)
    os.makedirs(os.path.join(root, ".git"), exist_ok=True)
    open(os.path.join(root, ".gitignore"), "w").write("*.tmp\n")
    n = 0
    for c in range(copies):
        for f, b in files:
            d = os.path.join(root, f"copy{c}", os.path.dirname(f))
            os.makedirs(d, exist_ok=True)
            name = os.path.basename(f) + (".tmp" if r.random() < 0.1 else "")
            open(os.path.join(d, name), "wb").write(b)
            n += 1
    return n


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main():
    out = os.path.realpath(sys.argv[1])
    cleverlang = os.path.realpath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(__file__), "..", "..", "cleverlang"))
    unisrc = os.path.realpath(sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(__file__), "..", "..", "clever-regex", "out", "bench3", "corpus", "uni"))
    os.makedirs(out, exist_ok=True)
    files = sources(cleverlang)
    if not os.path.exists(os.path.join(out, "code.txt")):
        repeat_to(os.path.join(out, "code.txt"), [b for _, b in files], 200 * MiB)
    if not os.path.exists(os.path.join(out, "logs.txt")):
        logs(os.path.join(out, "logs.txt"), 200 * MiB)
    if not os.path.exists(os.path.join(out, "uni.txt")):
        repeat_to(os.path.join(out, "uni.txt"), [open(unisrc, "rb").read()], 200 * MiB)
    if not os.path.isdir(os.path.join(out, "tree")):
        tree(os.path.join(out, "tree"), files)
    for f in ("code.txt", "logs.txt", "uni.txt"):
        p = os.path.join(out, f)
        print(f"{sha(p)}  {f} ({os.path.getsize(p)} bytes)")
    nfiles = sum(len(fs) for _, _, fs in os.walk(os.path.join(out, "tree")))
    tbytes = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(os.path.join(out, "tree")) for f in fs)
    print(f"tree/: {nfiles} files, {tbytes} bytes (cleverlang sources at {cleverlang} x 8)")


if __name__ == "__main__":
    main()
