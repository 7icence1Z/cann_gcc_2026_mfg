# -*- coding: utf-8 -*-
"""v1481 零触发实测探针。

v1481 = v1480 + idrow + rowseg。rowseg（v1450）对整个内核只有**一行**语义改动：
    rowOK 里 `(!a.seg)` → 删掉，同时 `(!segGate)` 留着（见 d_rowseg.txt L19/L27）。
本脚本在 **v1482 的副本**上把那唯一一行改成 rowseg 的形态，其余一字不动，然后跑同一个
37 条插桩扫描 ⇒ 若 `rowOK` 合计从 3 764 掉到 0，v1481 的写端向量化就是零触发。

为什么可以拿 v1482 当载体：hoist（v1445）改的是同一行、方向相反（删 `(!segGate)`、留 `(!a.seg)`），
所以 v1482 与"只含 rowseg 的 v1481"在 rowOK 这一行之外完全相同；两支都是本包父包里同一行。
"""
import io, os, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "..", "ops", "radius", "v1482-stack1-idrow-hoist",
                   "op_kernel", "radius.cpp")

t = io.open(SRC, encoding="utf-8", newline="").read()
old = "const bool rowOK = bs && sk.burst && (!a.seg) && (!a.ignSame)"
new = "const bool rowOK = bs && sk.burst && (!a.ignSame) && (!segGate)"   # rowseg v1450 的形态
assert t.count(old) == 1, t.count(old)
t = t.replace(old, new)
assert "(a.k > 0) && (a.k <= 256) && (a.k % 4 == 0) && (ntab >= 8u)" in t
os.makedirs(os.path.join(HERE, "scratch"), exist_ok=True)
dst = os.path.join(HERE, "scratch", "rowseg_probe.cpp")
io.open(dst, "w", encoding="utf-8", newline="\n").write(t)
print("wrote", dst, len(t), "B")
