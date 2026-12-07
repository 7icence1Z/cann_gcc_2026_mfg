# -*- coding: utf-8 -*-
"""在 v605-c3skip 上生成两根探针：p2（造表后 return true）与 q1b（门控臂入口 return）。"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = "ops/radius/v605-c3skip/op_kernel/radius.cpp"
OUT = "build/_v549ab/probes"
src = io.open(BASE, encoding="utf-8").read()

A2 = (
    "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**"
    "（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
    "\n"
    "    for (int64_t qbase = qs0;"
)
I2 = (
    "    // 布局：`oIX` 槽位（NB*4 B）**保留不删**"
    "（基线 v355 的同一条理由：动布局会一次性改变所有槽地址）。\n"
    "    // [P2-605 · 只删不增] 造表完立刻返回 ⇒ P2 − P1 = 造表（每核 ntab 次标量 SetValue + 屏障）。\n"
    "    return true;\n"
    "\n"
    "    for (int64_t qbase = qs0;"
)
A_HALF = (
    "template <int DD>\n"
    "__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n"
    "                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {\n"
)
I_HALF = A_HALF + "    // [Q1B-605 · 只删不增] 进 fp16 门控臂立刻返回。\n    return;\n"

for name, anchor, repl in (("p2v605", A2, I2), ("q1bv605", A_HALF, I_HALF)):
    c = src.count(anchor)
    if c != 1:
        print("FAIL %s count=%d" % (name, c))
        sys.exit(1)
    out = src.replace(anchor, repl)
    p = os.path.join(OUT, name + ".cpp")
    io.open(p, "w", encoding="utf-8", newline="").write(out)
    print("%s %d B md5=%s" % (name, len(out.encode()), hashlib.md5(out.encode()).hexdigest().upper()))
