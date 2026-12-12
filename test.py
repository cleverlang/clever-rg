"""Run the compiled CLI on an isolated tree with fixed expected results."""
from pathlib import Path
import gzip
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

binary = Path(sys.argv[1] if len(sys.argv) > 1 else "out/clevergrep").resolve()
with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    env = dict(os.environ, PWD=str(root), CLEVER_ROOT=str(root), LC_ALL="C")

    def run(args, expected, status=0, ordered=True):
        p = subprocess.run([binary, *args], cwd=root, env=env, capture_output=True, timeout=30)
        actual = p.stdout.splitlines()
        if not ordered:
            actual.sort()
        if (p.returncode, actual, p.stderr) != (status, expected, b""):
            raise RuntimeError((args, p.returncode, actual[:8], p.stderr))

    (root / ".git").mkdir()
    (root / ".gitignore").write_text("*.tmp\n!keep.tmp\n")
    (root / "src").mkdir()
    for name in ("src/test.rs", "src/keep.tmp", "src/drop.tmp", ".hidden", "src/字.c"):
        (root / name).write_bytes(b"needle 51\nother line\n")
    files = [s.encode() for s in ("./src/keep.tmp", "./src/test.rs", "./src/字.c")]
    run(["--files", "."], files)
    run(["--files", "-g", "*.rs", "."], [b"./src/test.rs"])
    run(["-g", "*.rs", "-l", "needle", "."], [b"./src/test.rs"])
    run(["--files", "--sort", "none", "."], files, ordered=False)
    run(["-j", "1", "needle", "."], [f + b":needle 51" for f in files])
    run(["-l", r"needle [0-9]+", "."], files)
    run(["-c", "needle", "."], [f + b":1" for f in files])
    run(["missing", "."], [], 1)
    (root / "log.gz").write_bytes(gzip.compress(b"needle 55\n"))
    run(["-z", "needle", "log.gz"], [b"needle 55"])
    wide = root / "wide"
    wide.mkdir()
    names = [f"{i:04d}-" + "x" * 80 for i in range(1200)]
    for name in names:
        (wide / name).touch()
    run(["--files", "wide"], [("wide/" + n).encode() for n in names])
print("10 CLI checks passed")
