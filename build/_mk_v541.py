# -*- coding: utf-8 -*-
"""v541-segub: multi-batch (seg) cells load x into UB once; scalar scan reads UB instead of GM.

Lineage: ops/radius/v511-f2cast -> this package.  Single variable: the ADDRESS SPACE of the
per-point scalar read in `RadiusScanQuery` (GM -> UB).  Loop body, comparison, write order all
unchanged, so the output must be byte-identical (checked by the driver's HASH arms).

Basis (real machine, 4 new seg cells in build/devlab/wr/driver.cpp):
    seg D=2 fp32 n=512 -> 25.66 us, n=1024 -> 43.48 us  => 34.7 ns/point ~= 47 cycle/point
    same shape on the vector arm -> 9.90 us             => seg path is 2.6x and scales with n
"""
import hashlib
import io
import os
import shutil

SRC = "ops/radius/v511-f2cast"
DST = "ops/radius/v541-segub"
BYTES = 24576


def once(s, a, b, tag):
    n = s.count(a)
    assert n == 1, "[%s] hits %d (need 1)" % (tag, n)
    return s.replace(a, b)


UB_FN = """// [v541] \u4e0e `RadiusDist2` \u7684 fp32 \u652f**\u9010\u9879\u540c\u5f62**\uff0c\u53ea\u628a\u70b9\u4ece UB \u8bfb\u3002
//   \u591a\u6279 seg \u683c\uff1a\u6bcf\u6838 1 \u6761\u67e5\u8be2\u3001\u6bcf\u70b9 2~3 \u6b21**\u4f9d\u8d56\u7684 GM \u6807\u91cf\u8bfb**\uff08\u672c\u673a 47 cycle/\u70b9\uff09
//   \u21d2 \u628a x \u4e00\u6b21\u6027 DMA \u8fdb UB \u540e\u540c\u4e00\u5faa\u73af\u8bfb UB\u3002\u89e3\u7801/\u8fd0\u7b97\u987a\u5e8f/\u820d\u5165\u4e0e `RadiusDist2` \u5b8c\u5168\u4e00\u81f4\u3002
template <int DD>
__aicore__ inline float RadiusDist2Ub(const LocalTensor<float> &t, int64_t j,
                                      float y0, float y1, float y2) {
    const uint32_t o = (uint32_t)(j * DD);
    float a0 = t.GetValue(o) - y0;
    float a1 = t.GetValue(o + 1u) - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        float a2 = t.GetValue(o + 2u) - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

"""

PRE = """    // [v541] **\u672c\u53d1\u552f\u4e00\u53d8\u91cf**\uff1a\u591a\u6279\uff08seg\uff09\u683c\u628a x \u4e00\u6b21\u6027\u642c\u8fdb UB\uff0c\u6807\u91cf\u70b9\u8bfb\u4ece GM \u6362 UB\u3002
    //   \u672c\u673a\u5b9e\u6d4b\uff08driver.cpp \u7684 4 \u4e2a seg \u683c\uff0cwr511_seg_1215.txt\uff09\uff1a
    //     seg D=2 fp32 n=512 \u2192 25.66 us / n=1024 \u2192 43.48 us \u21d2 34.7 ns/\u70b9 \u2248 47 cycle/\u70b9\uff1b
    //     \u540c shape \u8d70\u5411\u91cf\u81c2 9.90 us \u21d2 \u94b1\u5168\u5728\u201c\u6bcf\u70b9 2~3 \u6b21\u4f9d\u8d56\u7684 GM \u6807\u91cf\u8bfb\u201d\u3002
    const bool segub = (!FP16) && ((int64_t)a.n * DD * 4 <= (int64_t)SEGUB_BYTES);
    tubLt = LocalTensor<float>(TPosition::VECCALC, 0u, (uint32_t)SEGUB_FLOATS);
    if (segub) {
        GlobalTensor<float> gxs;
        gxs.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x), (uint32_t)(a.n * DD));
        DataCopyExtParams cps;
        cps.blockCount = 1u;
        cps.blockLen = (uint32_t)((int64_t)a.n * DD * 4);
        cps.srcStride = 0u;
        cps.dstStride = 0u;
        cps.rsv = 0u;
        DataCopyPadExtParams<float> pps;
        pps.isPad = false;
        pps.leftPadding = 0u;
        pps.rightPadding = 0u;
        pps.paddingValue = 0.0f;
        DataCopyPad(tubLt, gxs, cps, pps);
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
    }
"""

OLD_CALL = """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
"""
NEW_CALL = """        if (segub) {
            RadiusScanQueryUb<DD>(i, xb, xe, yb, tubLt, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                  a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
        } else {
            RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame, a.o0, a.o1,
                                      a0, b0, a1, b1, a.probe, xbe, a.n, a.bhead);
        }
"""


def main():
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    p = DST + "/op_kernel/radius.cpp"
    t = io.open(p, encoding="utf-8", newline="").read()

    t = once(t, "// [v273] \u6309\u672c\u6838\u62e5\u6709\u7684\u4e24\u884c\u69fd\u533a\u95f4\u843d\u5199",
             UB_FN + "// [v273] \u6309\u672c\u6838\u62e5\u6709\u7684\u4e24\u884c\u69fd\u533a\u95f4\u843d\u5199", "ins-dist2ub")

    s0 = t.index("__aicore__ inline void RadiusScanQuery(int64_t i")
    s1 = t.index("__aicore__ inline void RadiusLoadPoint(")
    assert s0 < s1
    blk = t[s0:s1]
    n_dist = blk.count("RadiusDist2<DD, FP16>(xbase,")
    assert n_dist >= 4, "RadiusDist2 sites: %d" % n_dist
    nb = blk.replace("RadiusDist2<DD, FP16>(xbase,", "RadiusDist2Ub<DD>(tubLt,")
    nb = nb.replace("void RadiusScanQuery(", "void RadiusScanQueryUb(", 1)
    assert "__gm__ uint8_t *xbase" in nb
    nb = nb.replace("__gm__ uint8_t *xbase", "const LocalTensor<float> &tubLt")
    nb = nb.replace("xbase", "tubLt")
    nb = nb.rstrip()
    if nb.endswith("template <int DD, bool FP16>"):
        nb = nb[: -len("template <int DD, bool FP16>")].rstrip()
    hdr = ("// [v541] `RadiusScanQuery` \u7684 UB \u8bfb\u5b6a\u751f\u4f53\uff1a**\u9010\u5b57\u590d\u5236**\u540e\u53ea\u628a\u70b9\u8bfb\u6362\u6210 `RadiusDist2Ub`\uff0c\n"
           "//   \u5faa\u73af\u5c42\u6b21\u3001\u66f4\u5e8f\u3001\u5199\u5e8f\u3001\u7a7a\u69fd\u6536\u5c3e\u5168\u90e8\u4e0d\u52a8\u3002\n"
           "template <int DD>\n")
    t = once(t, "template <int DD, bool FP16>\n__aicore__ inline void RadiusLoadPoint(",
             hdr + nb + "\n\ntemplate <int DD, bool FP16>\n__aicore__ inline void RadiusLoadPoint(", "ins-ub-twin")

    anchor = ("    for (int64_t i = qs0; i < qs1; ++i) {\n"
              "        // \u6279\u8fb9\u754c\u53ea\u524d\u8fdb\uff1ai \u5355\u8c03 \u21d2 b \u5355\u8c03\n")
    t = once(t, anchor, "    LocalTensor<float> tubLt;\n" + PRE + anchor, "ins-preload")

    t = once(t, OLD_CALL, NEW_CALL, "call-site")

    # \u5e38\u91cf\u5fc5\u987b\u8fdb**\u6587\u4ef6\u4f5c\u7528\u57df**\uff1a`enum { NB = 2048 };` \u662f\u67d0\u4e2a struct \u7684\u6210\u5458\uff08\u7b2c\u4e00\u7248\u5c31\u628a\u5e38\u91cf\u585e\u8fdb\u53bb\u4e86\uff0c\u771f\u673a\u62a5 undeclared\uff09
    t = once(t, "// \u4e00\u5bf9\u70b9\u7684\u5e73\u65b9\u8ddd\u79bb",
             "// [v541] seg-UB \u8def\u7684 UB \u9884\u7b97\uff08\u5b57\u8282\uff09\u4e0e float \u4e2a\u6570\n"
             "enum { SEGUB_BYTES = %d };\n"
             "enum { SEGUB_FLOATS = %d };\n\n" % (BYTES, BYTES // 4) +
             "// \u4e00\u5bf9\u70b9\u7684\u5e73\u65b9\u8ddd\u79bb", "const")

    io.open(p, "w", encoding="utf-8", newline="").write(t)
    print("KERNEL_MD5= " + hashlib.md5(t.encode("utf-8")).hexdigest().upper())
    print("dist2ub_sites = %d  blk_lines = %d  tubLt = %d  lines = %d"
          % (n_dist, blk.count("\n"), t.count("tubLt"), t.count("\n")))


if __name__ == "__main__":
    main()
