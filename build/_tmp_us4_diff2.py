# -*- coding: utf-8 -*-
"""只读：v2006-us4-fast(6.44/6.87 那代) → v2221 现行 T85 的 RadiusSmallDirect 语句级 diff"""
import os, hashlib, difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, "ops", "radius")


def read(p):
    with open(p, "rb") as f:
        return f.read().decode("utf-8", "replace").replace("\r\n", "\n").replace("\r", "\n")


def extract(pkg):
    t = read(os.path.join(OPS, pkg, "op_kernel", "radius.cpp"))
    i = t.find("bool RadiusSmallDirect(")
    i = t.rfind("\n", 0, i) + 1
    j = t.find("{", i)
    d = 0
    k = j
    while k < len(t):
        if t[k] == "{":
            d += 1
        elif t[k] == "}":
            d -= 1
            if d == 0:
                break
        k += 1
    return t[i:k + 1], t.count("\n", 0, i) + 1


def code(body):
    out = []
    for n, ln in enumerate(body.split("\n"), 1):
        s = ln.strip()
        if not s or s.startswith("//") or s.startswith("*") or s.startswith("/*"):
            continue
        out.append((n, s))
    return out


import io
import sys
sys.stdout = io.open(os.path.join(ROOT, "build", "_tmp_us4_diff2.txt"), "w", encoding="utf-8", newline="\n")

A, B = "v2006-us4-fast", "v2136-c2-thin-unlock"
ba, la0 = extract(A)
bb, lb0 = extract(B)
ca, cb = code(ba), code(bb)
print("%s: L%d  正文 %d 行  md5 %s" % (A, la0, len(ca), hashlib.md5(ba.encode()).hexdigest()[:10]))
print("%s: L%d  正文 %d 行  md5 %s" % (B, lb0, len(cb), hashlib.md5(bb.encode()).hexdigest()[:10]))
sm = difflib.SequenceMatcher(None, [s for _, s in ca], [s for _, s in cb], autojunk=False)
nd = na = 0
blocks = []
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    nd += i2 - i1
    na += j2 - j1
    blocks.append((tag, i1, i2, j1, j2))
print("净：删 %d 行 / 增 %d 行；公共 %d/%d = %.1f%%" %
      (nd, na, sum(k.size for k in sm.get_matching_blocks()), len(ca),
       100.0 * sum(k.size for k in sm.get_matching_blocks()) / len(ca)))
print()
for n, (tag, i1, i2, j1, j2) in enumerate(blocks, 1):
    print("### 块 %d  %s  A[%d:%d] -> B[%d:%d]" % (n, tag, i1, i2, j1, j2))
    for x in range(i1, i2):
        print("   - A%-4d %s" % (ca[x][0], ca[x][1][:168]))
    for y in range(j1, j2):
        print("   + B%-4d %s" % (cb[y][0], cb[y][1][:168]))
    print()
