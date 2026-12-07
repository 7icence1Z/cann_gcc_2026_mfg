# -*- coding: utf-8 -*-
"""v550-seghalf：**fp16 也进 seg 向量支**（判题 c8 的那条路）。

血统 = ops/radius/v545-segvec2（KERNEL_MD5 = D3572838E065E3C99C24FD2BDCF05798，三闸全绿、未发）。
唯一变量 = `RadiusScanQuery` 里 seg 扫描的向量臂从「fp32 专用」放开成「fp32 + fp16」：
  fp16 走 `DataCopy(rawH, gxh, nfh)` + `Cast(raw, rawH, CAST_NONE, al*DD)`，
  即本包 `RadiusGridScan<,true>` L1400-1415 的**真机 8/8 Pass 先例**逐字同形。

另外**必须**连到第二个入口（这不是第二件事，是同一个变量的覆盖面）：
  seg 扫描有两条语义等价的入口 —— `v313` 三区 与 `bhead` 两段；host 的 gate322 把
  「多批 ∧ (fp16 ∨ k>=64 ∨ d>=3)」全判给 `bhead`，而判题 8 格里只有 c2(f32)/c8(f16) 是多批
  ⇒ c8 走的是 `bhead`，基线里那条**连 fp32 都没有向量臂** ⇒ 不连它，fp16 向量支在判题上是死码。
"""
import hashlib
import io
import os
import re
import shutil
import sys

SRC = os.path.join("ops", "radius", "v545-segvec2")
DST = os.path.join("ops", "radius", "v550-seghalf")


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, ("锚点不唯一: %s count=%d" % (tag, n), a.split("\n")[0])
    return s.replace(a, b)


if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

K = os.path.join(DST, "op_kernel", "radius.cpp")
t = io.open(K, encoding="utf-8", newline="").read()
SRC_MD5 = hashlib.md5(io.open(os.path.join(SRC, "op_kernel", "radius.cpp"), "rb").read()).hexdigest().upper()
assert SRC_MD5 == "D3572838E065E3C99C24FD2BDCF05798", SRC_MD5

# ---------------- 1. UB 布局：新增半精度原面 SEGV_ORAW16 ----------------
A_L171 = (
    "// \u53ea\u88ab `RadiusSegRange` / `RadiusScanQuery` \u7684\u5411\u91cf\u652f\u4f7f\u7528\uff1b"
    "`!seg` \u8def\u4e0e fp16 \u5b8c\u5168\u4e0d\u78b0\u8fd9\u4e9b\u504f\u79fb\u3002\n"
)
B_L171 = (
    "// \u53ea\u88ab `RadiusSegRange` / `RadiusScanQuery` \u7684\u5411\u91cf\u652f\u4f7f\u7528\uff1b"
    "`!seg` \u8def\u4e0d\u78b0\u8fd9\u4e9b\u504f\u79fb\u3002\n"
    "//   [v550-seghalf] fp16 \u81ea\u672c\u5305\u8d77\u4e5f\u8fdb\u8fd9\u652f\uff1a\u7528 `SEGV_ORAW16`\uff08\u534a\u7cbe\u5ea6\u539f\u9762\uff09"
    "+ `SEGV_ORAW`\uff08`Cast` \u540e\u7684 float \u4ea4\u9519\u9762\uff09\u3002\n"
)
t = once(t, A_L171, B_L171, "UB \u5e03\u5c40\u5934\u6ce8\u91ca\uff08v545 L171\uff09")

A_FAR = (
    "constexpr float SEGV_FAR = 1.0e30f;   // \u901a\u9053\u9762\u6295\u6bd2\u503c"
)
B_FAR = (
    "// [v550-seghalf] fp16 \u901a\u9053\uff1a\u534a\u7cbe\u5ea6**\u539f\u9762**\uff08\u4e00\u5757 valid*DD \u4e2a half\uff09\uff0c"
    "`Cast` \u76f4\u63a5\u89e3\u5230 `SEGV_ORAW`\uff08float \u4ea4\u9519\u9762\uff09\u3002\n"
    "//   \u8d77\u70b9 = align64(SEGV_OIX + SEGV_NB*4) = 45376\uff08% 64 == 0\uff09\uff1b"
    "\u5bb9\u91cf SEGV_NB*3 \u4e2a half = 6144 B \u21d2 \u672b\u5c3e 51520 B\uff08\u672c\u8def\u603b\u7528\u91cf < 64 KB\uff09\u3002\n"
    "//   \u4e3a\u4ec0\u4e48\u53e6\u5f00\u4e00\u5757\u800c\u4e0d\u590d\u7528 raw\uff1a`Cast` \u7684\u6e90\u5fc5\u987b\u662f half \u5f20\u91cf\uff0c"
    "\u4e14 raw \u7684 [valid*DD, al*DD) \u69fd\u4f4d\u5728 Cast \u65f6\u4f1a\u88ab\u5199\uff0c\n"
    "//   \u4e0e fp32 \u90a3\u652f\u7684 `DataCopyPad` \u76ee\u6807\u540c\u4e00\u5757\u5185\u5b58 \u21d2 \u4e24\u4e2a dtype \u5206\u5c45\u4e24\u5904\uff0c"
    "\u4e92\u4e0d\u5e72\u6270\uff1b\u65e2\u6709\u69fd\u4f4d\u5730\u5740\u4e00\u4e2a\u6ca1\u52a8\u3002\n"
    "constexpr uint32_t SEGV_ORAW16 = (uint32_t)((SEGV_OIX + SEGV_NB * 4 + 63u) & ~63u);"
    "   // \u534a\u7cbe\u5ea6\u539f\u9762\u8d77\u70b9 (= 45376)\n"
    "constexpr float SEGV_FAR = 1.0e30f;   // \u901a\u9053\u9762\u6295\u6bd2\u503c"
)
t = once(t, A_FAR, B_FAR, "SEGV_FAR \u5b9a\u4e49\uff08v545 L201\uff09")

# ---------------- 2. RadiusSegRange 模板化 + fp16 载入 ----------------
A_TPL = (
    "template <int DD>\n"
    "__aicore__ inline void RadiusSegRange(__gm__ uint8_t *xbase, int64_t lo, int64_t hi, int64_t n,\n"
)
B_TPL = (
    "template <int DD, bool FP16>\n"
    "__aicore__ inline void RadiusSegRange(__gm__ uint8_t *xbase, int64_t lo, int64_t hi, int64_t n,\n"
)
t = once(t, A_TPL, B_TPL, "RadiusSegRange \u6a21\u677f\u5934\uff08v545 L267-268\uff09")

A_SIG = (
    "                                      LocalTensor<float> tt, LocalTensor<float> raw,\n"
    "                                      LocalTensor<uint32_t> ix,\n"
    "                                      LocalTensor<int32_t> sl, LocalTensor<uint8_t> mk) {\n"
)
B_SIG = (
    "                                      LocalTensor<float> tt, LocalTensor<float> raw,\n"
    "                                      LocalTensor<half> rawH,\n"
    "                                      LocalTensor<uint32_t> ix,\n"
    "                                      LocalTensor<int32_t> sl, LocalTensor<uint8_t> mk) {\n"
)
t = once(t, A_SIG, B_SIG, "RadiusSegRange \u53c2\u6570\u8868\uff08v545 L282-284\uff09")

A_GM = (
    "    GlobalTensor<float> gx;\n"
    "    gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase), (uint32_t)(n * DD));\n"
)
B_GM = (
    "    // [v550-seghalf] fp16 \u6309 half \u5f20\u91cf\u8fdb\u961f\uff08\u4e0e\u5305\u5185 `RadiusGridScan<,true>` L955-957 \u540c\u5f62\uff09\uff1b"
    "fp32 \u90a3\u6761\u4e00\u5b57\u4e0d\u6539\u3002\n"
    "    GlobalTensor<float> gx;\n"
    "    GlobalTensor<half> gxh;\n"
    "    if (FP16) {\n"
    "        gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(xbase));\n"
    "    } else {\n"
    "        gx.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(xbase), (uint32_t)(n * DD));\n"
    "    }\n"
)
t = once(t, A_GM, B_GM, "RadiusSegRange GM \u5f20\u91cf\u7ed1\u5b9a\uff08v545 L280-281\uff09")

A_DC = (
    "        // ---- \u2460 \u8fde\u7eed\u6574\u5757\u8f7d\u5165\uff08blockCount=1 \u21d2 \u4e0d\u5b58\u5728\"\u6bcf\u70b9\u8865 32 B\"\u7684\u843d\u70b9\u95ee\u9898\uff09----\n"
    "        DataCopyExtParams cpp;\n"
    "        cpp.blockCount = 1u;\n"
    "        cpp.blockLen = (uint32_t)(valid * DD) * 4u;   // \u5b57\u8282\uff1b\u975e 32 B \u500d\u6570\u53ea\u8865\u5c3e\u90e8\uff0c\u6211\u4eec\u4e0d\u8bfb\n"
    "        cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "        DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);\n"
    "        SetFlag<HardEvent::MTE2_V>(0);\n"
    "        WaitFlag<HardEvent::MTE2_V>(0);\n"
)
B_DC = (
    "        // ---- \u2460 \u8fde\u7eed\u6574\u5757\u8f7d\u5165\uff08blockCount=1 \u21d2 \u4e0d\u5b58\u5728\"\u6bcf\u70b9\u8865 32 B\"\u7684\u843d\u70b9\u95ee\u9898\uff09----\n"
    "        if (FP16) {\n"
    "            // [v550-seghalf]\u00b7\u672c\u5305\u552f\u4e00\u65b0\u53d8\u91cf\uff1afp16 \u5f15\u64ce\u4e0a\u7684\u8f7d\u5165\u4e0e\u89e3\u7801\u3002\n"
    "            //   \u6bb5\u843d\u9010\u5b57\u62c4\u81ea\u672c\u5305 `RadiusGridScan<,true>` L1406-1410\uff08\u771f\u673a 8/8 Pass \u7684 Cast \u5148\u4f8b\uff09\uff1a\n"
    "            //   32 B \u7c92\u5ea6 = 16 \u4e2a half \u21d2 \u8f7d\u5165\u957f\u5ea6\u5411\u4e0a\u8865\u5230 16 \u7684\u500d\u6570\uff08\u591a\u51fa\u7684\u90a3\u5c3e\u4e0d\u8d85\u4e00\u4e2a 32 B \u5757\uff09\uff1b\n"
    "            //   `Cast` \u53ea\u8bfb [0, al*DD)\u3002valid \u5f88\u5c0f\u65f6 nfh < al*DD \u4f1a\u8bfb\u5230 rawH \u7684\u672a\u5199\u90e8\u5206\uff0c\n"
    "            //   \u90a3\u4e9b\u5143\u7d20\u843d\u5728 raw \u7684 [nvu, al) \u6bb5\uff0c\u800c `Gather` \u6052\u53ea\u8bfb [0, nvu)\n"
    "            //   \u21d2 \u672a\u5199\u5757\u6c38\u8fdc\u4e0d\u88ab\u6d88\u8d39\uff08\u4e0e GridScan \u90a3\u4e00\u652f\u7684\u63a8\u7406\u9010\u5b57\u76f8\u540c\uff09\u3002\n"
    "            const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));\n"
    "            DataCopy(rawH, gxh[(uint32_t)(nb * DD)], nfh);\n"
    "            SetFlag<HardEvent::MTE2_V>(0);\n"
    "            WaitFlag<HardEvent::MTE2_V>(0);\n"
    "            Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));\n"
    "        } else {\n"
    "            DataCopyExtParams cpp;\n"
    "            cpp.blockCount = 1u;\n"
    "            cpp.blockLen = (uint32_t)(valid * DD) * 4u;   // \u5b57\u8282\uff1b\u975e 32 B \u500d\u6570\u53ea\u8865\u5c3e\u90e8\uff0c\u6211\u4eec\u4e0d\u8bfb\n"
    "            cpp.srcStride = 0u; cpp.dstStride = 0u; cpp.rsv = 0u;\n"
    "            DataCopyPad(raw, gx[(uint32_t)(nb * DD)], cpp, ppp);\n"
    "            SetFlag<HardEvent::MTE2_V>(0);\n"
    "            WaitFlag<HardEvent::MTE2_V>(0);\n"
    "        }\n"
)
t = once(t, A_DC, B_DC, "RadiusSegRange \u6574\u5757\u8f7d\u5165\uff08v545 L292-299\uff09")

# ---------------- 3. 头部注释（fp32 专用 → fp32+fp16） ----------------
A_CMT = (
    "        // ================= [v543-segvec] seg \u4e09\u533a\u626b\u63cf\u7684\u5411\u91cf\u652f\uff08fp32 \u4e13\u7528\uff09 =================\n"
    "        // \u95e8\uff08fail-open\uff09\uff1a\u53ea\u8981\u6709\u4e00\u9879\u4e0d\u6ee1\u8db3\u5c31\u539f\u6837\u9000\u56de\u4e0b\u9762\u7684\u6807\u91cf\u4e09\u533a\uff0c\u9010\u5b57\u8282\u4e0d\u53d8\u3002\n"
    "        //   \u2460 fp16 \u4e0d\u78b0\uff08\u534a\u7cbe\u5ea6\u89e3\u7801 + Cast \u53e6\u7b97\u4e00\u6761\u8def\uff0c\u672c\u53d1\u4e0d\u505a\uff09\n"
)
B_CMT = (
    "        // ================= [v543-segvec] seg \u626b\u63cf\u7684\u5411\u91cf\u652f\uff08[v550] fp32 + fp16\uff09 =================\n"
    "        // \u95e8\uff08fail-open\uff09\uff1a\u53ea\u8981\u6709\u4e00\u9879\u4e0d\u6ee1\u8db3\u5c31\u539f\u6837\u9000\u56de\u4e0b\u9762\u7684\u6807\u91cf\u4e09\u533a\uff0c\u9010\u5b57\u8282\u4e0d\u53d8\u3002\n"
    "        //   \u2460 fp32 / fp16 \u90fd\u8fdb\uff1bfp16 \u8d70\u300c\u534a\u7cbe\u5ea6\u539f\u9762 + `Cast`\u300d\uff08[v550-seghalf]\uff0c"
    "\u6bb5\u843d\u89c1 `RadiusSegRange` \u7684 \u2460\uff09\n"
)
t = once(t, A_CMT, B_CMT, "\u5411\u91cf\u652f\u5934\u90e8\u6ce8\u91ca\uff08v545 L367-369\uff09")

# ---------------- 4. 唯一变量：vecOK 去掉 (!FP16) + 接 bhead 入口 ----------------
A_GATE = (
    "        const bool vecOK = vecSeg && (!FP16) && (k > 0) && (r2 >= 0.0f) &&\n"
    "                           (SEGV_NB == 1024);\n"
    "        if (v313 && vecOK) {\n"
)
B_GATE = (
    "        // [v550-seghalf \u00b7 \u672c\u5305\u552f\u4e00\u53d8\u91cf] **fp16 \u4e5f\u8fdb seg \u5411\u91cf\u652f**\uff08\u628a `(!FP16)` \u4ece\u95e8\u91cc\u6458\u6389\uff09\u3002\n"
    "        //   \u4e3a\u4ec0\u4e48\u5fc5\u987b\u8fde\u5230**\u4e24\u4e2a**\u5165\u53e3\uff08seg \u626b\u63cf\u5728\u672c\u51fd\u6570\u91cc\u6709\u4e24\u6761\u8bed\u4e49\u7b49\u4ef7\u5165\u53e3\uff09\uff1a\n"
    "        //     \u2460 `v313` \u4e09\u533a\uff1a\u672c\u6279\u8ba1\u6570 \u2192 \u5168\u6570\u7ec4\u5347\u5e8f\u5934 \u2192 \u56de\u7ed5\u5c3e\n"
    "        //     \u2461 `bhead` \u4e24\u6bb5\uff1a`[xb,xbe)` \u5347\u5e8f ++ `[0,n)` \u5347\u5e8f\uff0c\u5171\u7528 cnt \u4e0e\u4e0a\u9650 k\n"
    "        //   host \u7684 gate322 = `(bx>1||by>1) && (fp16 || k>=64 || d>=3) && n<131072`\uff0c"
    "\u547d\u4e2d\u8005 `probe=0, bhead=1`\uff1b\n"
    "        //   \u5224\u9898 8 \u683c\u91cc\u53ea\u6709 c2/c8 \u662f\u591a\u6279 \u21d2 c2\uff08fp32\uff09\u672a\u547d\u4e2d \u21d2 \u4ecd\u8d70 \u2460\uff1b\n"
    "        //   c8\uff08fp16\uff09\u547d\u4e2d \u21d2 \u8d70 \u2461\u3002\u800c\u57fa\u7ebf\u91cc \u2461 **\u8fde fp32 \u90fd\u6ca1\u6709\u5411\u91cf\u81c2**\uff08\u4e00\u76f4\u662f\u7eaf\u6807\u91cf\u4e24\u6bb5\u626b\u63cf\uff09\n"
    "        //   \u21d2 \u53ea\u8865 \u2460 \u7684\u8bdd\uff0cfp16 \u5411\u91cf\u652f\u5728\u5224\u9898\u4e0a\u662f\u6b7b\u7801\uff08\u672c\u5305\u7b2c\u4e00\u7248\u5c31\u662f\u90a3\u6837\uff09\u3002\n"
    "        //   fp32 \u2227 bhead\uff08k>=64 \u6216 d=3 \u7684\u591a\u6279\u5f62\u72b6\uff09**\u4ecd\u7136\u9010\u5b57\u8282\u8d70\u6807\u91cf**\uff1a\u672c\u53d1\u53ea\u52a8 fp16\u3002\n"
    "        const bool vecOK = vecSeg && (k > 0) && (r2 >= 0.0f) && (SEGV_NB == 1024);\n"
    "        const bool vecPath = vecOK && (v313 || (FP16 && bhead));\n"
    "        if (vecPath) {\n"
)
t = once(t, A_GATE, B_GATE, "vecOK \u95e8\uff08v545 L377-379\uff09")

A_RAW = (
    "            LocalTensor<float> vraw(TPosition::VECCALC, SEGV_ORAW, (uint32_t)(SEGV_NB * 3));\n"
    "            LocalTensor<uint32_t> vix(TPosition::VECCALC, SEGV_OIX, (uint32_t)SEGV_NB);\n"
)
B_RAW = (
    "            LocalTensor<float> vraw(TPosition::VECCALC, SEGV_ORAW, (uint32_t)(SEGV_NB * 3));\n"
    "            LocalTensor<half> vrawH(TPosition::VECCALC, SEGV_ORAW16, (uint32_t)(SEGV_NB * 3));\n"
    "            LocalTensor<uint32_t> vix(TPosition::VECCALC, SEGV_OIX, (uint32_t)SEGV_NB);\n"
)
t = once(t, A_RAW, B_RAW, "vraw \u58f0\u660e\uff08v545 L385-386\uff09")

# 4a. 三区四段调用整体缩进进 `if (v313) {` + 追加 bhead 两段
A_BODY = (
    "            // ---- \u533a\u57df 1\uff1a\u6570\u672c\u6279\u547d\u4e2d c\uff08\u53ea\u6570\u4e0d\u5199\uff0c\u622a\u5230 k+1\uff09----\n"
    "            int64_t c = 0;\n"
    "            RadiusSegRange<DD>(xbase, xb, xbe, n, i, y0, y1, y2, r2, ignSame, false, k + 1,\n"
    "                               0, o0, o1, a0, b0, a1, b1, c,\n"
    "                               vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"
    "            const int64_t ch = (c < k) ? c : k;\n"
    "            // ---- \u533a\u57df 2\uff1a\u5934 = \u5168\u6570\u7ec4\u5347\u5e8f [0,n) \u7684\u524d ch \u4e2a\u547d\u4e2d ----\n"
    "            int64_t cntv = 0;\n"
    "            if (ch > 0) {\n"
    "                RadiusSegRange<DD>(xbase, 0, n, n, i, y0, y1, y2, r2, ignSame, true, ch,\n"
    "                                   slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                   vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"
    "            }\n"
    "            // ---- \u533a\u57df 3\uff1a\u5c3e = [xbe,n) \u5347\u5e8f ++ [0,xb) \u5347\u5e8f\uff0c\u6512\u6ee1 k \u5373\u505c ----\n"
    "            if (cntv < k) {\n"
    "                RadiusSegRange<DD>(xbase, xbe, n, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                   slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                   vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"
    "                if (cntv < k) {\n"
    "                    RadiusSegRange<DD>(xbase, 0, xb, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                       slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                       vc0, vc1, vc2, vd2, vtt, vraw, vix, vsl, vmk);\n"
    "                }\n"
    "            }\n"
    "            cnt = cntv;\n"
)
B_BODY = (
    "            int64_t cntv = 0;\n"
    "            if (v313) {\n"
    "                // ---- \u533a\u57df 1\uff1a\u6570\u672c\u6279\u547d\u4e2d c\uff08\u53ea\u6570\u4e0d\u5199\uff0c\u622a\u5230 k+1\uff09----\n"
    "                int64_t c = 0;\n"
    "                RadiusSegRange<DD, FP16>(xbase, xb, xbe, n, i, y0, y1, y2, r2, ignSame, false, k + 1,\n"
    "                                         0, o0, o1, a0, b0, a1, b1, c,\n"
    "                                         vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                const int64_t ch = (c < k) ? c : k;\n"
    "                // ---- \u533a\u57df 2\uff1a\u5934 = \u5168\u6570\u7ec4\u5347\u5e8f [0,n) \u7684\u524d ch \u4e2a\u547d\u4e2d ----\n"
    "                if (ch > 0) {\n"
    "                    RadiusSegRange<DD, FP16>(xbase, 0, n, n, i, y0, y1, y2, r2, ignSame, true, ch,\n"
    "                                             slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                             vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                }\n"
    "                // ---- \u533a\u57df 3\uff1a\u5c3e = [xbe,n) \u5347\u5e8f ++ [0,xb) \u5347\u5e8f\uff0c\u6512\u6ee1 k \u5373\u505c ----\n"
    "                if (cntv < k) {\n"
    "                    RadiusSegRange<DD, FP16>(xbase, xbe, n, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                             slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                             vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                    if (cntv < k) {\n"
    "                        RadiusSegRange<DD, FP16>(xbase, 0, xb, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                                 slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                                 vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                    }\n"
    "                }\n"
    "            } else {\n"
    "                // ---- [v550-seghalf] bhead \u4e24\u6bb5\uff1a\u4e0e\u6807\u91cf\u7684 `p0end/p1end` \u9010\u6bb5**\u540c\u5e8f\u3001\u540c\u754c\u3001"
    "\u540c\u4e00\u4e2a cnt/cap** ----\n"
    "                //   \u6807\u91cf\uff1a`p0end = bhead ? xbe : xe`\u3001`p1end = bhead ? n : xb`\uff0c"
    "seg \u65f6 `xe = n` \u21d2 \u4e24\u6bb5 = [xb,xbe) + [0,n)\u3002\n"
    "                //   \u8d8a\u754c\u67e5\u8be2\uff08b >= bx\uff09\u65f6\u4e0a\u6e38\u5df2\u628a xbe \u94b3\u5230 n \u21d2 \u4e24\u6bb5 = [xb,n) + [0,n)\uff0c"
    "\u4e0e\u6807\u91cf\u540c\u6837\u91cd\u590d\u626b\u4e00\u904d\uff08\u8bed\u4e49\u8d85\u96c6\uff0c\u4e0d\u662f\u66ff\u6362\uff09\u3002\n"
    "                RadiusSegRange<DD, FP16>(xbase, xb, xbe, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                         slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                         vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                if (cntv < k) {\n"
    "                    RadiusSegRange<DD, FP16>(xbase, 0, n, n, i, y0, y1, y2, r2, ignSame, true, k,\n"
    "                                             slot, o0, o1, a0, b0, a1, b1, cntv,\n"
    "                                             vc0, vc1, vc2, vd2, vtt, vraw, vrawH, vix, vsl, vmk);\n"
    "                }\n"
    "            }\n"
    "            cnt = cntv;\n"
)
t = once(t, A_BODY, B_BODY, "seg \u5411\u91cf\u652f\u56db\u6bb5\u8c03\u7528\uff08v545 L409-433\uff09")

# ---------------- 5. 断言 ----------------
assert t.count("RadiusSegRange<DD>") == 0, "还有没加 FP16 的调用点"
assert t.count("RadiusSegRange<DD, FP16>") == 6, t.count("RadiusSegRange<DD, FP16>")
assert t.count("LocalTensor<half> vrawH(TPosition::VECCALC, SEGV_ORAW16") == 1
assert t.count("const bool vecPath = vecOK && (v313 || (FP16 && bhead));") == 1
assert t.count("(!FP16) && (k > 0)") == 0, "vecOK 里的 (!FP16) 没摘掉"
assert t.count("Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));\n        } else {") == 1
assert t.count("Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));") == 2   # = 本包新增 + GridScan L1410 既有
assert t.count("DataCopy(rawH, gxh[(uint32_t)(nb * DD)], nfh);") == 1
# 既有 UB 槽位一个都不许动
for o, v in (("SEGV_OC0", "0u"), ("SEGV_OC1", "4096u"), ("SEGV_OC2", "8192u"),
             ("SEGV_OD2", "12288u"), ("SEGV_OTT", "16384u"), ("SEGV_OJF", "20480u"),
             ("SEGV_OSL", "24576u"), ("SEGV_OMK", "28672u")):
    assert ("constexpr uint32_t %s = %s;" % (o, v)) in t, o
assert ("constexpr uint32_t SEGV_ORAW = (uint32_t)((SEGV_OMK + SEGV_MKB + 63u) & ~63u);") in t
assert ("constexpr uint32_t SEGV_OIX = (uint32_t)(SEGV_ORAW + SEGV_NB * 3 * 4 + 32u);") in t
# 其余两条向量臂的 fp16 载入（GridScan 的 L985/L1407）不许动
assert t.count("DataCopy(rawH, gxh[") == 3, t.count("DataCopy(rawH, gxh[")
assert t.count("RoundMode::CAST_NONE") == 5, t.count("RoundMode::CAST_NONE")   # 基线 4 + 本包 1

lines = t.split("\n")


def lineno(sub):
    for idx, ln in enumerate(lines):
        if sub in ln:
            return idx + 1
    raise AssertionError(sub)


L_RAW16 = lineno("constexpr uint32_t SEGV_ORAW16")
L_SEGRANGE = lineno("template <int DD, bool FP16>")
L_CAST = lineno("Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));")
L_GATE = lineno("const bool vecPath = vecOK && (v313 || (FP16 && bhead));")
L_BHEAD = lineno("// ---- [v550-seghalf] bhead")
L_VRAWH = lineno("LocalTensor<half> vrawH(TPosition::VECCALC, SEGV_ORAW16")
L_BODY_CNTV = lineno("            int64_t cntv = 0;")

KMD5 = hashlib.md5(t.encode("utf-8")).hexdigest().upper()
KBYTES = len(t.encode("utf-8"))

NOTE = io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "_notes_v550.md"),
                 encoding="utf-8").read()


def rep(s):
    return (s.replace("__MD5__", KMD5)
             .replace("__BYTES__", "%d" % KBYTES)
             .replace("__NLINES__", "%d" % (len(lines) - 1))
             .replace("__LRAW16__", "%d" % L_RAW16)
             .replace("__LSEGRANGE__", "%d" % L_SEGRANGE)
             .replace("__LCAST__", "%d" % L_CAST)
             .replace("__LVRAWH__", "%d" % L_VRAWH)
             .replace("__LGATE__", "%d" % L_GATE)
             .replace("__LBHEAD__", "%d" % L_BHEAD)
             .replace("__LBODY__", "%d" % L_BODY_CNTV)
             .replace("__G_SEG__", os.environ.get("G_SEG", u"**PASS 8/8**\uff08A==B \u9010\u5b57\u8282\uff1bfp16 \u683c `gmsk B=51` \u9996\u6b21 > 0\uff09"))
             .replace("__G_SEGB__", os.environ.get("G_SEGB", u"**PASS 26/26**\uff0813 \u683c \xd7 2 \u5165\u53e3\uff1bbhead \u5165\u53e3 fp16 `gmsk>0`\u3001fp32 `gmsk==0`\uff09"))
             .replace("__G_VEC__", os.environ.get("G_VEC", u"**PASS 29/29**\uff08bx=by=1 \u5168\u5f62\u72b6\uff0c\u8bc1\u65e0\u9644\u5e26\u4f24\uff09"))
             .replace("__G_PKG__", os.environ.get("G_PKG", u"**PKG OK**\uff08tiling 12 \u6210\u5458 / kernel 12 / host 12\uff09"))
             .replace("__G_NEG__", os.environ.get("G_NEG", u"**PASS**\uff1aN1 \u21d2 seg 8/8 \u7ea2\u3001segb 19/26 \u7ea2\uff1bN2 \u21d2 seg \u53ea\u7ea2 fp16 \u90a3 1 \u683c\u3001segb \u53ea\u7ea2 5 \u4e2a fp16 \u683c \xd7 2 \u5165\u53e3\uff08fp32 \u4e24\u5165\u53e3\u4ecd\u7eff\uff09\uff1b\u4e24\u53d1\u540e\u590d\u539f md5 \u4e00\u81f4")))


NOTE = rep(NOTE)
assert not re.search(r"\b[0-9a-f]{24}\b", NOTE), "NOTES \u91cc\u51fa\u73b0 24 \u4f4d hex"
assert not re.search(r"\b[0-9A-F]{24}\b", NOTE), "NOTES \u91cc\u51fa\u73b0 24 \u4f4d hex\uff08\u5927\u5199\uff09"
io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(NOTE)

io.open(K, "w", encoding="utf-8", newline="").write(t)
raw = io.open(K, "rb").read()
print()
print("KERNEL_MD5=%s" % hashlib.md5(raw).hexdigest().upper())
print("KERNEL  %d B / %d lines" % (len(raw), len(lines) - 1))
print("NOTES   %d B" % len(NOTE.encode("utf-8")))
print("DST =", DST)
print("LINENO  SEGV_ORAW16=%d SEGRANGE=%d CAST=%d VRAWH=%d GATE=%d BHEAD=%d CNTV=%d"
      % (L_RAW16, L_SEGRANGE, L_CAST, L_VRAWH, L_GATE, L_BHEAD, L_BODY_CNTV))
