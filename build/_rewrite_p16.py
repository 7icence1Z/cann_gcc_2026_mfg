# -*- coding: utf-8 -*-
"""把 twinned 的 patch 16 改写成「烧量编码的强制臂」+ 新增 Wr511Burn 助手。"""
import io

P = "build/devlab/wr/wr511_mk.py"
s = io.open(P, encoding="utf-8").read()

start = s.index("    # ---- 16. ")
end = s.index('     "force arms bit9-bit12"),') + len('     "force arms bit9-bit12"),')

NEW = '''    # ---- 16. 烧时间助手（"哪条臂跑了"的信号发生器）----
    #   只在本 devlab 孪生包里存在；判题包（v511 血统）没有这段 ⇒ 永不进判题。
    ("op_kernel/radius.cpp",
     "template <int DD, bool FP16>\\n__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "// [WR511] 烧时间助手：1 权重 = 30000 次 64 位串行乘加（同 [v319] 尺子口径，平台实测 70 us/权重）。\\n"
     "//   把「这条臂跑没跑」编码进耗时（跑了才烧）⇒ 一发读出路由 + 各臂实测代价。\\n"
     "__aicore__ inline void Wr511Burn(const RadiusCoreArgs &a, uint32_t w) {\\n"
     "    if (w == 0u) { return; }\\n"
     "    const int64_t iters = static_cast<int64_t>(w) * 30000LL;\\n"
     "    uint64_t acc = 0;\\n"
     "    for (int64_t t = 0; t < iters; ++t) { acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t); }\\n"
     "    if (acc == 0x5DEECE66DULL) { a.o0[0] = -777777LL; }\\n"
     "}\\n"
     "\\n"
     "template <int DD, bool FP16>\\n"
     "__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
     "burn helper"),

    # ---- 17. 强制臂（bit9=512 门控 / bit10=1024 网格 / bit11=2048 桶 / bit12=4096 倒扫）----
    #   每条强制臂带**专属烧量** ⇒ Δ 直接解出"跑了哪条、成没成"；臂真实代价 = Δ − 已知烧量（70 us/权重）。
    ("op_kernel/radius.cpp",
     "#ifdef RADIUS_HAVE_VEC\\n    // [v368 · 第 158 炮] **本发唯一变量**：进臂门从 `!a.seg` 松成 `(!a.seg || a.bx == 1)`。",
     "#ifdef RADIUS_HAVE_VEC\\n"
     "    // ---- [WR511] 强制臂：diag bit=0 时一字不执行（判题路径不受影响）----\\n"
     "    if ((a.diag & 512u) != 0u) {                                               // bit9 门控臂 +8\\n"
     "        if (FP16) { RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1); }\\n"
     "        else      { RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1); }\\n"
     "        Wr511Burn(a, 8u);\\n"
     "        return;\\n"
     "    }\\n"
     "    if ((a.diag & 1024u) != 0u) {                                              // bit10 网格臂: 成+2 / 败+16\\n"
     "        if (RadiusGridScan<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 2u); return; }\\n"
     "        Wr511Burn(a, 16u);\\n"
     "    }\\n"
     "    if ((a.diag & 2048u) != 0u) {                                              // bit11 桶臂: 成+4 / 败+32\\n"
     "        if (!FP16 && RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { Wr511Burn(a, 4u); return; }\\n"
     "        Wr511Burn(a, 32u);\\n"
     "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\\n"
     "        return;\\n"
     "    }\\n"
     "    if ((a.diag & 4096u) != 0u) {                                              // bit12 倒扫臂 +16\\n"
     "        RadiusRunRangeBlocked<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);\\n"
     "        Wr511Burn(a, 16u);\\n"
     "        return;\\n"
     "    }\\n"
     "    // [v368 · 第 158 炮] **本发唯一变量**：进臂门从 `!a.seg` 松成 `(!a.seg || a.bx == 1)`。",
     "force arms with burns"),'''

s = s[:start] + NEW + s[end:]
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("rewritten, %d bytes" % len(s))
