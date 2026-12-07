# -*- coding: utf-8 -*-
"""[v2097] 重建 op_kernel/radius.cpp = 父包 v2091 逐字节 + **只** 打 Lever B（!spOK 批处理）。

Lever A（pCN 搬 UB / 融合写 out0 / 删 Stage 6）经实测证伪，不再落盘：
  见 build/v2097_gate/_out/NOTE_LeverA.md（本脚本旁证：cnt 槽是**全局查询号**，跨核共享）。
"""
import hashlib
import io
import os

ROOT = r"D:\cann_gcc_2026_mfg"
PAR = os.path.join(ROOT, "ops", "radius", "v2091-f1-qbt-csr", "op_kernel", "radius.cpp")
DST = os.path.join(ROOT, "ops", "radius", "v2097-csr-batch-s5-fuse-o0", "op_kernel", "radius.cpp")

with io.open(PAR, "r", encoding="utf-8", newline="") as f:
    t = f.read()
print("parent bytes", len(t.encode("utf-8")), "CRLF", t.count("\r\n"))

# ---------------------------------------------------------------- patch A：!spOK 批头
OLD_A = """                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    uint64_t nh = 0;
                    GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),
                               u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                               true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nh;
"""

NEW_A = """                    // ===== [v2097 · Lever B] 批内 `nb` 条查询的 `GatherMask` **一次发完 + 一次 V→S** =====
                    //   父包此处是**逐查询** `GatherMask` + **逐查询** `PipeBarrier<PIPE_ALL>()` ⇒ 每条查询
                    //   一次 V→S 地板（BLUEPRINT §4-B 指的就是这道每查询地板）。改成与 `spOK` 路**同构**：
                    //   落点 `u.dd[tq*as]`（槽宽 `as >= al` ⇒ 单次写不越槽；`nb*as = w <= pcap` ⇒ 不越
                    //   `u.dd`）；伪池 `u.ppj` 与掩码切片与 `spOK` 路逐字节同源；预填 `-1.0f` 使 `nh < al`
                    //   的尾槽天然为 -1（标量 / qsArm 路只读 `[0, nh)`，不读尾槽）。
                    //   `u.dd` 在此刻已死（它是本轮 `dB`，`CompareScalar` 之后不再被读；下一轮批头重铺）。
                    Duplicate(u.dd, -1.0f, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    LocalTensor<int32_t> ddI = u.dd.template ReinterpretCast<int32_t>();
                    uint64_t nhv[16];
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        GatherMask(ddI[(uint32_t)(tq * as)], u.ppj.template ReinterpretCast<int32_t>(),
                                   u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                                   true, al, {1, 1, 0, 0}, nhv[tq]);
                        if (tq + 1 < nb) { PipeBarrier<PIPE_V>(); }
                    }
                    PipeBarrier<PIPE_ALL>();          // 整个批 **一次** V→S：`nhv[]` 全部可见
#ifdef RADIUS_PROBE
                    RadiusProbeHook(14, 1);           // [v2097] 探针：`!spOK` 批（Lever B）真执行，每批 +1
#endif
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    LocalTensor<int32_t> hitT = ddI[(uint32_t)(tq * as)];
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nhv[tq];
"""
assert t.count(OLD_A) == 1, "A anchor count %d" % t.count(OLD_A)
t = t.replace(OLD_A, NEW_A, 1)

# ---------------------------------------------------------------- patch B/C/D：命中取自本查询的 UB 槽
PATCHES = [
    ("const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));",
     "const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)hitT.GetValue((uint32_t)t));"),
    ("Muls(qkf, u.hits.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad8);",
     "Muls(qkf, hitT.template ReinterpretCast<float>(), -1.0f, (uint32_t)pad8);"),
    ("Cast(qpl, u.hits.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad8);",
     "Cast(qpl, hitT.template ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)pad8);"),
]
for old, new in PATCHES:
    assert t.count(old) == 1, "patch anchor count %d: %r" % (t.count(old), old[:60])
    t = t.replace(old, new, 1)

with io.open(DST, "w", encoding="utf-8", newline="\n") as f:
    f.write(t)
print("written", DST)
print("CRLF", t.count("\r\n"), "bytes", len(t.encode("utf-8")))
print("md5", hashlib.md5(t.encode("utf-8")).hexdigest())
