# -*- coding: utf-8 -*-
"""diff v1483-stack1 vs v940-c2vec: hunk census + surplus-line census + forbidden-token scan.

The multiset check is the rigorous one: a line that merely MOVED (stack2 reorders emission) is
not a surplus line, so `Counter(1483) - Counter(940)` contains exactly the mechanisms' own text.
"""
import difflib
import hashlib
import io
import os
import sys
from collections import Counter

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_out")
os.makedirs(OUT, exist_ok=True)


def rd(p):
    return io.open(p, encoding="utf-8", newline="").read()


A = rd(os.path.join(ROOT, "ops", "radius", "v940-c2vec", "op_kernel", "radius.cpp"))
B = rd(os.path.join(ROOT, "ops", "radius", "v1483-stack1", "op_kernel", "radius.cpp"))
la, lb = A.split("\n"), B.split("\n")

print("v940  %d lines %d B md5=%s" % (len(la), len(A.encode()), hashlib.md5(A.encode()).hexdigest().upper()))
print("v1483 %d lines %d B md5=%s" % (len(lb), len(B.encode()), hashlib.md5(B.encode()).hexdigest().upper()))
print("Δbytes = %+d (%.2f%%)" % (len(B.encode()) - len(A.encode()),
                                 100.0 * (len(B.encode()) - len(A.encode())) / len(A.encode())))

d = list(difflib.unified_diff(la, lb, fromfile="v940-c2vec", tofile="v1483-stack1", n=3, lineterm=""))
io.open(os.path.join(OUT, "diff_v1483_vs_v940.diff"), "w", encoding="utf-8", newline="\n").write("\n".join(d) + "\n")

hunks = [l for l in d if l.startswith("@@")]
plus = [l for l in d if l.startswith("+") and not l.startswith("+++")]
minus = [l for l in d if l.startswith("-") and not l.startswith("---")]
print("\nunified diff: %d hunks, %d added / %d removed lines, %d bytes" % (
    len(hunks), len(plus), len(minus), len("\n".join(d).encode())))
for h in hunks:
    print("  " + h)

# ---- multiset surplus ----
ca, cb = Counter(la), Counter(lb)
surplus = []
for line, cnt in cb.items():
    extra = cnt - ca.get(line, 0)
    if extra > 0:
        surplus += [line] * extra
gone = []
for line, cnt in ca.items():
    extra = cnt - cb.get(line, 0)
    if extra > 0:
        gone += [line] * extra

FORBID = ["DataCopyPad", "blockLen", "srcStride", "dstStride", "padding", "dummy", "isPad",
          "PaddingMode", "PadExtParams"]
print("\nsurplus lines (in v1483, not in v940): %d   |   vanished: %d" % (len(surplus), len(gone)))
bad = [(t, l) for l in surplus for t in FORBID if t in l]
print("forbidden-token surplus hits: %d" % len(bad))
for t, l in bad:
    print("   !! %-14s %s" % (t, l.strip()[:150]))
print("vanished forbidden-token lines: %d" % len([l for l in gone if any(t in l for t in FORBID)]))
for l in gone:
    if any(t in l for t in FORBID):
        print("   -- %s" % l.strip()[:150])

BUCKETS = [
    ("lchain(帧交错)", ["Lmax", "perQF", "ubBase", "LMAXH", "capAl", "capL0", "fq[", "fy0", "fy1",
                        "fy2", "fqi", "fqr", "fct", "fsv", "lchain", "LVMK_A", "wslot", "nslotMx"]),
    ("gmask(掩码槽)", ["oMSK", "nwtot", "pmsk", "GatherMask", "nw", "msk"]),
    ("stack2(发射重排)", ["RadiusVecGateScan", "stack2", "ROT"]),
]
print("\nsurplus line classification:")
tot = 0
for name, keys in BUCKETS:
    hit = [l for l in surplus if any(k in l for k in keys)]
    tot += len(hit)
    print("  %-18s %4d" % (name, len(hit)))
other = [l for l in surplus if not any(k in l for _, ks in BUCKETS for k in ks)]
print("  %-18s %4d" % ("(其他)", len(other)))
for l in other[:60]:
    print("      | " + l.rstrip()[:160])
print("\nnonzero source lines added: %d" % len([l for l in surplus if l.strip()]))
print("nonzero source lines removed: %d" % len([l for l in gone if l.strip()]))
