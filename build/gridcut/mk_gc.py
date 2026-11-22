# -*- coding: utf-8 -*-
"""g1 拆解（h1 空槽收尾 / h2 攒批 flush）+ 空槽向量填充刀（h1k）。
只读 ops/radius/v592-bdknob/op_kernel/radius.cpp（= bd592 真源，md5 已核）。
"""
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")
BASE = "ops/radius/v592-bdknob/op_kernel/radius.cpp"
OUT = "build/_v549ab/probes"
src = io.open(BASE, encoding="utf-8").read()

A1 = """        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {
"""
I1 = A1 + "            continue;   // [g1] 只删不增\n"


def one(s, a, r, tag):
    c = s.count(a)
    if c != 1:
        print("FAIL %s count=%d" % (tag, c))
        sys.exit(1)
    return s.replace(a, r)


g1 = one(src, A1, I1, "g1")

# h1 = g1 + 跳过空槽收尾（外层 q 循环体第一行 continue）
H1A = """        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
"""
h1 = one(g1, H1A, H1A + "            continue;   // [h1] 只删不增：跳过空槽收尾\n", "h1")

# h2 = g1 + 跳过攒批 flush（if (sk.burst) 块第一行 continue）
H2A = """        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----
        if (sk.burst) {
            SetFlag<HardEvent::S_MTE3>(0);"""
h2 = one(g1, H2A, """        // ---- [v464] chunk 攒批落 GM：两行各一次 DataCopyPad（块内切片上限 WCHUNK 槽）----
        if (sk.burst) {
            continue;   // [h2] 只删不增：跳过攒批 flush
            SetFlag<HardEvent::S_MTE3>(0);""", "h2")

# ---------------------------------------------------------------- h1k = 刀
# 刀：空槽 (-1,-1) 从「逐槽标量 RadiusPut2」改成「chunk 起点一次向量 Duplicate 铺满」。
#   仅 burst 路（槽值本来就走 UB）生效；非 burst 路一字不改（仍逐槽 RadiusPut 到 GM）。
PREFILL = """        if (sk.burst) {
            // [h1k] 整段 chunk 槽缓冲先铺 int64 -1（int32 视图 ×2，-1 的 32 位全 1 ⇒ int64 = -1）
            LocalTensor<int32_t> w0i(TPosition::VECCALC, oW0, (uint32_t)(WSLOT * 2));
            LocalTensor<int32_t> w1i(TPosition::VECCALC, oW1, (uint32_t)(WSLOT * 2));
            Duplicate(w0i, (int32_t)-1, (uint32_t)(nslot * 2));
            Duplicate(w1i, (int32_t)-1, (uint32_t)(nslot * 2));
            PipeBarrier<PIPE_ALL>();   // V 铺完 → 标量写命中槽 / 后续 MTE3 读
        }

"""
h1k = one(src, A1, PREFILL + A1, "h1k-prefill")

FILLA = """        for (int64_t q = 0; q < nq; ++q) {
            const int64_t i = qbase + q;
            const int64_t cs = (int64_t)qct.GetValue((uint32_t)q);
"""
h1k = one(h1k, FILLA, """        if (!sk.burst) {   // [h1k] burst 路已由上面的向量铺底覆盖
""" + FILLA, "h1k-gate")

FILLB = """                RadiusPut2(sk, a, i * kk + c, -1, -1, a0, b0, a1, b1);
            }
        }
"""
h1k = one(h1k, FILLB, FILLB + """        }
""", "h1k-close")

os.makedirs(OUT, exist_ok=True)
for name, txt in (("h1", h1), ("h2", h2), ("h1k", h1k)):
    p = os.path.join(OUT, name + ".cpp")
    io.open(p, "w", encoding="utf-8", newline="").write(txt)
    print("%-4s %7d B md5=%s" % (name, len(txt.encode()), hashlib.md5(txt.encode()).hexdigest().upper()[:12]))
