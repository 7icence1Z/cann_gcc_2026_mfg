"""Prepare A and B in a new directory outside Git. Never change the baseline."""
import argparse
import hashlib
import runpy
import shutil
import subprocess
from pathlib import Path

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("base", type=Path)
ap.add_argument("output", type=Path)
args = ap.parse_args()
base = args.base.resolve(strict=True)
out = args.output.resolve()
if out == base or base in out.parents or out.exists():
    ap.error("output must be a fresh directory outside the baseline")
ancestor = next(p for p in out.parents if p.is_dir())
if subprocess.run(["git","rev-parse","--show-toplevel"],cwd=ancestor,
                  capture_output=True).returncode == 0:
    ap.error("output must be outside a Git checkout")
p = Path("op_kernel/radius.cpp")
raw = (base / p).read_bytes().replace(b"\r\n",b"\n")
builder = runpy.run_path(str(Path(__file__).resolve().parent/"row0"/"build_row0.py"))
if hashlib.md5(raw).hexdigest() != builder["BASE_MD5"]:
    ap.error("base is not pinned v373-ntab, even after LF normalization")
variant = builder["produce"](raw.decode("utf-8")).encode("utf-8")
out.mkdir(parents=True, exist_ok=False)
for name, code in [("A-v373",raw),("B-row0-final-group",variant)]:
    dst = out/name
    shutil.copytree(base,dst,ignore=shutil.ignore_patterns(".git","__pycache__"))
    (dst/p).write_bytes(code)
    print(f"{name} {hashlib.sha256(code).hexdigest()}")
