# -*- coding: utf-8 -*-
"""v2335 -> v2363 的合并改动行号表（只打印 opcode 范围，不打印内容）。"""
import difflib
import io


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


a = load("ops/radius/v2335-us4-fma/op_kernel/radius.cpp")
b = load("ops/radius/v2363-uspipe-nofma/op_kernel/radius.cpp")
print("v2335 %d lines -> v2363 %d lines" % (len(a) - 1, len(b) - 1))
sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag == "equal":
        continue
    print("%-8s v2335[%4d:%4d] (%d 行)  ->  v2363[%4d:%4d] (%d 行)"
          % (tag, i1 + 1, i2, i2 - i1, j1 + 1, j2, j2 - j1))
