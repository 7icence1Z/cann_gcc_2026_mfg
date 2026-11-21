"""Prepare fresh test copies. Does not edit the checkout, commit or contact GitHub."""
import argparse
import hashlib
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_MD5 = "7cb9b829557423c8f0d011d845853aca"
STEPS = {
    "A-v373": (),
    "B-dense-prefix": ("patches/01-dense-exact-prefix.diff",),
    "C-store-guard": ("patches/02-hit-store-guard-hoist.diff",),
    "D-t2-64b-diagnostic": ("t2/patches/02-t2-64b-insurance.diff",),
    "E-t2-32b-local-only": ("t2/patches/02-t2-64b-insurance.diff", "t2/patches/03-t2-32b-local-only.diff"),
}

ap = argparse.ArgumentParser(description=__doc__)
ap.add_argument("baseline", type=Path, help="Path to ops/radius/v373-ntab")
ap.add_argument("destination", type=Path, help="A fresh output directory outside the checkout")
a = ap.parse_args()
base = a.baseline.resolve(strict=True)
dest = a.destination.resolve()
if base == dest or base in dest.parents:
    ap.error("destination must not be the baseline or inside it")
ancestor = next(p for p in (dest, *dest.parents) if p.is_dir())
git_root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=ancestor, capture_output=True, text=True)
if git_root.returncode == 0:
    ap.error("destination must be outside a Git checkout")
kernel = Path("op_kernel/radius.cpp")
if hashlib.md5((base / kernel).read_bytes()).hexdigest() != BASE_MD5:
    ap.error("baseline kernel does not match pinned v373")
dest.mkdir(parents=True, exist_ok=False)
for name, patches in STEPS.items():
    path = dest / name
    shutil.copytree(base, path, ignore=shutil.ignore_patterns(".git","__pycache__"))
    for patch in patches:
        p = HERE / patch
        subprocess.run(["git", "apply", "--check", str(p)], cwd=path, check=True)
        subprocess.run(["git", "apply", str(p)], cwd=path, check=True)
    print(f"{name}  {(hashlib.sha256((path/kernel).read_bytes()).hexdigest())}")
