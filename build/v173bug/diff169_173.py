# -*- coding: utf-8 -*-
"""Full-tree diff v169-fullscan vs v173-closedattrg (read-only)."""
import difflib
import pathlib
import hashlib
import sys

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
A = ROOT / "ops/radius/v169-fullscan"
B = ROOT / "ops/radius/v173-closedattrg"


def md5(p):
    return hashlib.md5(p.read_bytes()).hexdigest()


out = []
fa = {str(p.relative_to(A)) for p in A.rglob("*") if p.is_file()}
fb = {str(p.relative_to(B)) for p in B.rglob("*") if p.is_file()}
out.append("only_v169: %s" % sorted(fa - fb))
out.append("only_v173: %s" % sorted(fb - fa))
for f in sorted(fa & fb):
    ta = (A / f).read_text(encoding="utf-8", errors="replace").splitlines()
    tb = (B / f).read_text(encoding="utf-8", errors="replace").splitlines()
    d = list(difflib.unified_diff(ta, tb, fromfile="v169/" + f, tofile="v173/" + f,
                                  lineterm="", n=2))
    if d:
        ch = sum(1 for x in d if x[:1] in "+-" and not x.startswith(("+++", "---")))
        out.append("=" * 70)
        out.append("FILE: %s  changed-lines: %d" % (f, ch))
        out.append("md5 v169 = " + md5(A / f))
        out.append("md5 v173 = " + md5(B / f))
        out.extend(d)
    else:
        out.append("=" * 70)
        out.append("FILE: %s IDENTICAL  md5 = %s" % (f, md5(A / f)))

txt = "\n".join(out) + "\n"
with open(ROOT / "build/v173bug/diff169_173.txt", "w", encoding="utf-8", newline="\n") as fh:
    fh.write(txt)
print("written, %d lines" % len(out))
