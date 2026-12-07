# -*- coding: utf-8 -*-
"""稠密臂 `RadiusGridScan`（c3 真正的臂）内部 4 刀 · 只删不增。

g1  wave 循环体第一行 `continue;`      ⇒ 只剩 y 载入 + 空槽收尾 + 攒批 flush
g2  逐查询循环之前 `continue;`         ⇒ + 平面载入 / Cast / Duplicate / Gather（内存段）
g3  `PipeBarrier<PIPE_V>()`(掩码前) `continue;` ⇒ + d2 六条向量算术 + CompareScalar（算术段）
g4  `for (int64_t r = 0; ...` 之前 `continue;`  ⇒ + GatherMask（压实段）
   Q0 − g4 = 标量取回循环（sel.GetValue × nh + RadiusPut2）
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

BASE = "ops/radius/v592-bdknob/op_kernel/radius.cpp"
OUT = "build/_v549ab/probes"
src = io.open(BASE, encoding="utf-8").read()
os.makedirs(OUT, exist_ok=True)

A1 = """        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
"""
I1 = A1 + "            continue;   // [g1] 只删不增\n"

A2 = """            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
"""
I2 = """            continue;   // [g2] 只删不增：跳过逐查询段
            // ---- 逐查询：一次稠密向量扫描 + 位压缩 + 压缩下标（零标量复核）----
"""

A3 = """                PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码
"""
I3 = """                continue;   // [g3] 只删不增：跳过 GatherMask + 取回
                PipeBarrier<PIPE_V>();     // CompareScalar 写掩码 → GatherMask 读掩码
"""

A4 = """                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
"""
I4 = """                continue;   // [g4] 只删不增：跳过标量取回
                for (int64_t r = 0; r < nh && cntq < kk; ++r) {
"""

for name, anchor, repl in (("g1", A1, I1), ("g2", A2, I2), ("g3", A3, I3), ("g4", A4, I4)):
    c = src.count(anchor)
    if c != 1:
        print("FAIL %s count=%d" % (name, c))
        sys.exit(1)
    out = src.replace(anchor, repl)
    p = os.path.join(OUT, name + ".cpp")
    io.open(p, "w", encoding="utf-8", newline="").write(out)
    print("%s %d B md5=%s" % (name, len(out.encode()), hashlib.md5(out.encode()).hexdigest().upper()))
