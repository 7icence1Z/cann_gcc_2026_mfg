# -*- coding: utf-8 -*-
"""体检 build/shotlog.tsv 的控制字节，判断是不是 v1035 那行引入的。"""
import pathlib
from collections import Counter

p = pathlib.Path(__file__).resolve().parent.parent / "shotlog.tsv"
b = p.read_bytes()
rowstart = b.rfind(b"v1035-celltailvec")
hs = b.rfind(b"\n", 0, rowstart) + 1
mine, old = b[hs:], b[:hs]


def ctrl(x):
    return [c for c in x if c < 32 and c not in (10, 13)]


print("total bytes       ", len(b))
print("my row bytes      ", len(mine), " ctrl in my row  ", len(ctrl(mine)))
print("old bytes         ", len(old), " ctrl in old part", len(ctrl(old)))
print("ctrl byte values  ", Counter(ctrl(old)).most_common(8))
lines = old.split(b"\n")
bad = [(i + 1, Counter(ctrl(l)).most_common(3)) for i, l in enumerate(lines) if ctrl(l)]
print("bad line count    ", len(bad))
print("first 6 bad lines ", bad[:6])
