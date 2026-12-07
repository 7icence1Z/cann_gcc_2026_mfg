# -*- coding: utf-8 -*-
# v2045-csr-v4 生成器：从 v2043-combo-t3 复制 4 文件，落 3 处改动
#   ① 删掉整块 `RadiusC6UbXBand` 臂（+ RadiusXb* 三个 helper + 调用点）=> c6 回 `RadiusUbDirect`
#   ② 升级 1：`RadiusCsrUB` 模板化，DD==3 放开排池到 nmax=2048（pcap 3072 / ccap 1024 / 专用尾段）
#   ③ 升级 2：阶段 5 `o1` 写回整批化（批首一次 Duplicate / 批尾一次 Cast + 一次 MTE3_V）
# 纪律：只新建，不改任何既有文件；LF-only；每个 anchor 必须命中 1 次，否则 SystemExit。
import hashlib
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2043-combo-t3')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2045-csr-v4')


def rep(t, old, new, n=1):
    c = t.count(old)
    if c != n:
        raise SystemExit('ANCHOR 命中 %d 次（要求 %d）：\n%s' % (c, n, old[:200]))
    return t.replace(old, new)


def span(t, a, b, new, tag):
    """把 [a, b)（a/b 是字面量，b 含在删除范围内）整段换成 new"""
    if t.count(a) != 1:
        raise SystemExit('[%s] 起点命中 %d 次' % (tag, t.count(a)))
    if t.count(b) != 1:
        raise SystemExit('[%s] 终点命中 %d 次' % (tag, t.count(b)))
    i = t.index(a)
    j = t.index(b, i) + len(b)
    return t[:i] + new + t[j:]


def main():
    with io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='') as f:
        t = f.read()
    if '\r\n' in t:
        raise SystemExit('源文件不是 LF-only')
    n0 = len(t.encode('utf-8'))

    # =========================================================== (1) 删 c6 臂
    a1 = '// ======== [v2036 \u00b7 \u552f\u4e00\u53d8\u91cf] c6 \u5355\u6279'
    a2 = '// ======== [v1982 \u00b7 \u6a21\u5757 M3] UB \u76f4\u626b\u81c2'
    if t.count(a1) != 1 or t.count(a2) != 1:
        raise SystemExit('c6 \u81c2\u951a\u70b9\u5f02\u5e38')
    i = t.rindex('\n', 0, t.index(a1)) + 1
    j = t.rindex('\n', 0, t.index(a2)) + 1
    if j <= i:
        raise SystemExit('c6 \u81c2\u533a\u95f4\u5f02\u5e38')
    t = t[:i] + t[j:]

    # 调用点
    t = rep(t, """        // [v2036] \u672c\u53d1\u552f\u4e00\u53d8\u91cf\uff1ac6 \u5355\u6279 1D x \u5206\u6876\u7a84\u5e26\u81c2\uff08\u5e76\u5217\u5728\u65e7\u81c2\u524d\uff0c
        //   \u95e8\u5185\u81ea\u5e26\u4e0e `RadiusUbDirect` \u9010\u5b57\u540c\u6784\u7684\u5168\u5957 fail-closed\uff0c
        //   \u4efb\u4e00\u6761\u4e0d\u6210\u7acb\u90fd\u65e0\u635f\u9000\u56de\u65e7\u81c2\uff09\u3002
        if (RadiusC6UbXBand<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }""",
            """        // [v2045 \u00b7 \u552f\u4e00\u53d8\u91cf\u2460] v2036 \u7684 c6 UB-CSR \u7a84\u5e26\u81c2**\u6574\u5757\u5220\u9664**\uff1a
        //   v2036 \u628a c6 \u4ece 237 us \u62c9\u5230 1604 us\uff086.7x \u6162\uff09\u662f\u5224\u9898\u673a\u5b9e\u6d4b\u7684\u8d1f\u4f18\u5316\uff1b
        //   \u5220\u6389\u81c2\u4f53\u4e0e\u8c03\u7528\u70b9\u540e\uff0cc6 \u56de\u5230\u8840\u7edf `RadiusUbDirect`\uff0c\u8fdb\u81c2\u95e8\u4e0e
        //   v2041/v2043 \u4e4b\u524d\u9010\u5b57\u76f8\u540c\u3002\u4e5f\u4e3a\u4e0b\u9762\u4e24\u4e2a\u5347\u7ea7\u817e\u51fa\u5185\u8054\u9884\u7b97\u3002
        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }""")

    # =========================================================== (2) DD==3 的 k \u95e8
    t = rep(t, """    if (a.k < 32 || (a.k & 7) != 0 || a.k > 2048) { return false; }""",
            """    if (a.k < 32 || (a.k & 7) != 0 || a.k > 2048) { return false; }
    //   [v2045] DD==3 \u7684\u6574\u884c\u5199\u56de\u7f13\u51b2 `row64` = `hits` \u7684 int64 \u89c6\u56fe\uff0c\u53ea\u6709
    //   `pcap/2 = 1536` \u4e2a int64 \u69fd\u3002`kk8 = 2048` \u4f1a\u8d8a\u754c\u5199\u8fdb `qcb`\uff0c\u6240\u4ee5 DD==3 \u628a `k`
    //   \u6536\u5230 1024\uff08\u5e76\u4fdd\u7559 512 \u69fd\u4f59\u91cf\uff09\uff1bc5 \u662f k=64\uff0c\u5b8c\u5168\u4e0d\u53d7\u5f71\u54cd\u3002
    if (DD == 3 && a.k > 1024) { return false; }""")

    # =========================================================== (3) RadiusCsrUB \u6a21\u677f\u5316
    NEW_STRUCT = u"""// ===== [v2045 \u00b7 \u5347\u7ea7 1] `RadiusCsrUB` \u53c2\u6570\u5316\uff1aDD==2\uff08c4\uff09\u4e0e v2043 **\u9010\u5b57\u8282\u76f8\u540c**\uff0cDD==3\uff08c5\uff09\u53e6\u5f00\u4e00\u7248 =====
//   DD==3 \u4e3a\u4f55\u8981\u53e6\u5f00\u4e00\u7248\uff1ac5 \u7684 `al64 \u2248 1728 > 1024` \u88ab v2041 \u7684 `al64 <= 1024` \u6574\u683c\u6321\u6b7b
//   \u21d2 \u4ece\u6765\u6ca1\u8fdb\u8fc7\u6392\u6c60\uff0c\u4e00\u76f4\u5728\u8dd1\u6807\u91cf\u63d2\u5165\u6392\u5e8f\u3002\u4e09\u5904\u653e\u677e\uff1a
//     \u2460 `nmax` 1024 -> 2048\uff08`sramp/off8` \u5404 2048 int32\uff0c`spA/spB` \u5404 2048 \u4e2a 8 B \u6392\u5e8f\u5bf9\uff09\uff1b
//     \u2461 `ccap` 1280 -> 1024\uff083D \u7684 C \u53ea\u6709 1000\uff1b9 \u5f20\u8868\u7701 9216 B\uff09\u4e0e `pcap` 4096 -> 3072\uff08\u7701 24576 B\uff09\uff1b
//     \u2462 DD==3 \u7684 `sramp/off8/spA/spB` \u5168\u90e8\u843d**\u4e13\u7528\u5c3e\u6bb5**\uff08\u4e0d\u502f\u540d\uff09\uff0c\u5cf0\u503c 191872 B <= 188 KB\u3002
//   `msk` \u4e24\u4e2a\u5b9e\u4f8b\u90fd\u56fa\u5b9a 512 B\uff1a\u5bf9\u6bd4\u6279 `w <= pcap <= 4096` lane \u21d2 512 B\uff1b
//   DD==3 \u82e5\u7528 `pcap/8 = 384` B \u4f1a\u5728 `w = 4096` \u65f6\u5199\u8fdb `hits`\uff08\u672c\u5305\u5fc5\u987b\u907f\u5f00\u7684\u771f bug\uff09\u3002
template <int DD>
struct RadiusCsrUB {
    static constexpr int ccap = (DD == 2) ? 1280 : 1024;    // \u683c\u6570\u4e0a\u9650\uff082D C=1024 / 3D C=1000\uff09+ \u4f59\u91cf
    static constexpr int pcap = (DD == 2) ? 4096 : 2048;    // \u5019\u9009\u6c60 lane \u4e0a\u9650\uff08\u4e5f\u662f\u5bf9\u6bd4\u6279\u7684 lane \u9884\u7b97\uff09
    static constexpr int nmax = (DD == 2) ? 1024 : 2048;    // [v2045] \u6392\u6c60\u81ea\u68c0\u53ef\u8fbe\u7684\u6700\u5927\u6392\u5e8f\u957f\u5ea6
    static constexpr int qblk = 128;     // P5 \u6bcf\u6b21\u5904\u7406\u7684\u67e5\u8be2\u5757
    static constexpr int pblk = 512;     // \u70b9\u5757\u626b\u63cf\u5757\u5927\u5c0f
    static constexpr int mskB = 512;     // [v2045] \u63a9\u7801\u5b57\u8282\uff1a`w <= pcap <= 4096` lane \u21d2 512 B
    // ---- \u504f\u79fb\u5168\u90e8\u7531 ccap/pcap \u63a8\u51fa\uff08DD==2 \u4ee3\u5165\u540e\u4e0e v2043 \u786c\u7f16\u7801\u9010\u4e2a\u76f8\u7b49\uff09----
    static constexpr int oPX = 9 * ccap * 4;                // 9 \u5f20 ccap \u8868\u4e4b\u540e
    static constexpr int oPY = oPX + pcap * 4;
    static constexpr int oPZ = oPY + pcap * 4;
    static constexpr int oPJ = oPZ + pcap * 4;
    static constexpr int oDD = oPJ + pcap * 4;
    static constexpr int oTM = oDD + pcap * 4;
    static constexpr int oMK = oTM + pcap * 4;
    static constexpr int oHT = oMK + mskB;
    static constexpr int oQC = oHT + pcap * 4;
    static constexpr int oQI = oQC + 3 * qblk * 4;
    static constexpr int oRW = oQI + qblk * 4;
    static constexpr int oHV = oRW + 3 * pblk * 4;
    static constexpr int oR3 = oHV + 3 * pblk * 2;
    // ---- \u4e0b\u9762\u56db\u6bb5\u4ec5 DD==3 \u7528\uff1bDD==2 \u6cbf\u7528 v2043 \u7684\u522b\u540d\u9009\u5740 ----
    static constexpr int oSR = oR3 + 2048 * 4;              // sramp 2048 x int32
    static constexpr int oOF = oSR + 2048 * 4;              // off8  2048 x int32
    static constexpr int oSA = oOF + 4096 * 4;              // spA   2048 \u5bf9 x 8 B
    static constexpr int oSB = oSA + 4096 * 4;              // spB   2048 \u5bf9 x 8 B
    static constexpr int srampOff = (DD == 2) ?  5120 : oSR;   // DD==2 \u6cbf\u7528 `cMy`
    static constexpr int off8Off  = (DD == 2) ? 20480 : oOF;   // DD==2 \u6cbf\u7528 `qMy`
    static constexpr int spAOff   = (DD == 2) ? 180736 : oSA;
    static constexpr int spBOff   = (DD == 2) ? 30720 : oSB;   // DD==2 \u6cbf\u7528\u6b7b\u6389\u7684 cAcc+qAcc
    static constexpr int ubEnd    = (DD == 2) ? 188928 : (oSB + 4096 * 4);
    LocalTensor<int32_t>  cOff {TPosition::VECCALC, 0 * ccap * 4, ccap};   // \u683c\u5168\u5c40\u8d77\u70b9\uff08\u7d27\u6392\uff09
    LocalTensor<int32_t>  cMy  {TPosition::VECCALC, 1 * ccap * 4, ccap};   // \u672c\u6838\u5728\u683c\u5185\u8d77\u70b9
    LocalTensor<int32_t>  cTot {TPosition::VECCALC, 2 * ccap * 4, ccap};   // \u683c\u5185\u70b9\u6570
    LocalTensor<int32_t>  qOff {TPosition::VECCALC, 3 * ccap * 4, ccap};   // \u67e5\u8be2\u683c\u5168\u5c40\u8d77\u70b9
    LocalTensor<int32_t>  qMy  {TPosition::VECCALC, 4 * ccap * 4, ccap};
    LocalTensor<int32_t>  qTot {TPosition::VECCALC, 5 * ccap * 4, ccap};
    LocalTensor<float>    cAcc {TPosition::VECCALC, 6 * ccap * 4, ccap};   // \u70b9\u76f4\u65b9\u56fe\u7d2f\u52a0 / \u5199\u6307\u9488
    LocalTensor<float>    qAcc {TPosition::VECCALC, 7 * ccap * 4, ccap};   // \u67e5\u8be2\u76f4\u65b9\u56fe / \u5199\u6307\u9488
    LocalTensor<float>    hrow {TPosition::VECCALC, 8 * ccap * 4, ccap};   // \u672c\u6838\u4e4b\u524d\u5404\u6838\u8ba1\u6570\u524d\u7f00
    LocalTensor<float>    ppx  {TPosition::VECCALC, oPX, pcap};            // \u6c60\uff08\u683c\u4e3b\u5e8f\uff09
    LocalTensor<float>    ppy  {TPosition::VECCALC, oPY, pcap};
    LocalTensor<float>    ppz  {TPosition::VECCALC, oPZ, pcap};
    LocalTensor<float>    ppj  {TPosition::VECCALC, oPJ, pcap};
    LocalTensor<float>    dd   {TPosition::VECCALC, oDD, pcap};            // d^2 \u7d2f\u52a0
    LocalTensor<float>    tmp  {TPosition::VECCALC, oTM, pcap};            // \u8ddd\u79bb\u4e2d\u8f6c / top-K \u9009\u62e9\u7f13\u51b2
    LocalTensor<uint8_t>  msk  {TPosition::VECCALC, oMK, mskB};
    LocalTensor<int32_t>  hits {TPosition::VECCALC, oHT, pcap};            // \u547d\u4e2d j\uff08\u683c\u4e3b\u5e8f\uff09
    LocalTensor<float>    qcb  {TPosition::VECCALC, oQC, 3 * qblk};
    LocalTensor<float>    qif  {TPosition::VECCALC, oQI, qblk};            // \u67e5\u8be2\u5168\u5c40\u53f7
    LocalTensor<float>    raw  {TPosition::VECCALC, oRW, 3 * pblk};
    LocalTensor<half>     halves{TPosition::VECCALC, oHV, 3 * pblk};
    // ===== \u6574\u884c\u5199\u56de\u7f13\u51b2\uff1a`row32` \u843d\u7a7a\u95f2\u5c3e\uff1b`row64` = `u.hits` \u7684 int64 \u89c6\u56fe =====
    LocalTensor<int32_t>  row32{TPosition::VECCALC, oR3, 2048};
    // ===== \u683c\u9996\u6392\u6c60\u5de5\u4f5c\u533a\uff08DD==2 \u6cbf\u7528 cMy/qMy \u4e0e\u6b7b\u6389\u7684 cAcc+qAcc\uff1bDD==3 \u7528\u4e0b\u9762\u7684\u4e13\u7528\u9009\u5740\uff09=====
    LocalTensor<int32_t>  sramp{TPosition::VECCALC, srampOff, (DD == 2) ? 1280 : 2048};
    LocalTensor<int32_t>  off8 {TPosition::VECCALC, off8Off,  (DD == 2) ? 1280 : 2048};
    LocalTensor<float>    spA  {TPosition::VECCALC, spAOff, (DD == 2) ? 2048 : 4096};
    LocalTensor<float>    spB  {TPosition::VECCALC, spBOff, (DD == 2) ? 2048 : 4096};
    //   `hblk` = \u9636\u6bb5 3 \u4e00\u6b21\u8bfb 8 \u884c\u7684\u4e2d\u8f6c\uff088*C float\uff09\uff0c\u94fa\u5728 `ppx..ppz` \u5730\u5740\u4e0a \u21d2 UB \u96f6\u589e\u957f\u3002
    //   [v2045] DD==3 \u7684 `ppx+ppy` \u53ea\u5269 24576 B\uff08\u88c5\u4e0d\u4e0b 32768 B\uff09\u21d2 \u653e\u5bbd\u5230 `ppx..ppz`\u3002
    LocalTensor<float>    hblk {TPosition::VECCALC, oPX, 8 * 1024};
    // `Duplicate<int64_t>` \u771f\u673a\u4e0d\u652f\u6301 \u21d2 \u6574\u884c\u52a0\u5bbd\u5199\u53ea\u80fd `Duplicate(int32)+Cast`\uff08v809 8/8 \u5df2\u8bc1\uff09\u3002
    __aicore__ inline LocalTensor<int64_t> row64() const { return hits.ReinterpretCast<int64_t>(); }
};
// ---- DD==2 \u5b9e\u4f8b\u7684\u5e03\u5c40\u9501\u6b7b\u4e3a v2043 \u7684\u786c\u7f16\u7801\u503c\uff08\u4efb\u4f55\u6539\u52a8\u90fd\u4f1a\u8ba9 c4 \u7684 UB \u5f62\u72b6\u8d70\u6837\uff09----
static_assert(RadiusCsrUB<2>::oPX == 46080, "v2045 DD==2 ppx offset must equal v2043");
static_assert(RadiusCsrUB<2>::oHT == 144896, "v2045 DD==2 hits offset must equal v2043");
static_assert(RadiusCsrUB<2>::oHV == 169472, "v2045 DD==2 halves offset must equal v2043");
static_assert(RadiusCsrUB<2>::oR3 == 172544, "v2045 DD==2 row32 offset must equal v2043");
static_assert(RadiusCsrUB<2>::ubEnd == 188928, "v2045 DD==2 UB peak must equal v2043");
static_assert(RadiusCsrUB<2>::spBOff + 2048 * 4 <= 40960, "v2045 DD==2 spB aliases dead cAcc/qAcc");
static_assert(RadiusCsrUB<2>::ubEnd <= 192512, "v2045 DD==2 csr UB end");
// ---- DD==3 \u5b9e\u4f8b\uff1a\u5cf0\u503c <= 188 KB\uff0c\u56db\u6bb5\u4e24\u4e24\u96f6\u91cd\u53e0 ----
static_assert(RadiusCsrUB<3>::ubEnd <= 188 * 1024, "v2045 RadiusCsrUB<3> peak must be <= 188 KB");
static_assert(RadiusCsrUB<3>::oSR >= RadiusCsrUB<3>::oR3 + 2048 * 4, "v2045 DD==3 sramp clear of row32");
static_assert(RadiusCsrUB<3>::oOF >= RadiusCsrUB<3>::oSR + 2048 * 4, "v2045 DD==3 off8 clear of sramp");
static_assert(RadiusCsrUB<3>::oSA >= RadiusCsrUB<3>::oOF + 2048 * 4, "v2045 DD==3 spA clear of off8");
static_assert(RadiusCsrUB<3>::oSB >= RadiusCsrUB<3>::oSA + 4096 * 4, "v2045 DD==3 spB clear of spA");
static_assert(RadiusCsrUB<3>::oPX + 8 * 1024 * 4 <= RadiusCsrUB<3>::oPJ + 2048 * 4,
              "v2045 DD==3 8-row hist staging aliases ppx..ppj only");
"""
    t = span(t, 'struct RadiusCsrUB {', 'static_assert(46080 + 8 * 1024 * 4 <= 78848, "v2023 8-row hist staging aliases ppx+ppy only");',
             NEW_STRUCT, 'struct')

    # =========================================================== (4) \u6392\u5e8f\u65cf
    t = rep(t, '__aicore__ inline void RadiusSort256(RadiusCsrUB &u, const LocalTensor<float> &sf,',
            'template <int DD>\n__aicore__ inline void RadiusSort256(RadiusCsrUB<DD> &u, const LocalTensor<float> &sf,')

    t = rep(t, '''__aicore__ inline void RadiusSortTabs(LocalTensor<int32_t> &sramp,
                                      LocalTensor<int32_t> &off8) {''',
            '''//   [v2045] \u957f\u5ea6\u53c2\u6570\u5316\uff1aDD==2 \u53ea\u9020\u5230 1024\uff08\u843d `cMy`/`qMy` \u7684 1280 \u5bb9\u91cf\u5185\uff09\uff0c
//   DD==3 \u9020\u5230 2048\uff08\u843d\u4e13\u7528 `sramp`/`off8`\uff09\u3002
__aicore__ inline void RadiusSortTabs(LocalTensor<int32_t> &sramp,
                                      LocalTensor<int32_t> &off8, int32_t nmax) {''')
    t = rep(t, 'for (int32_t sp = 8; sp < 1024; sp = sp << 1) {          // [v2041] 256 -> 1024',
            'for (int32_t sp = 8; sp < nmax; sp = sp << 1) {           // [v2045] 1024 -> nmax')
    t = rep(t, 'for (int32_t sp = 0; sp < 1024; sp += 64) {             // [v2041] 256 -> 1024',
            'for (int32_t sp = 0; sp < nmax; sp += 64) {               // [v2045] 1024 -> nmax')

    t = rep(t, '''__aicore__ inline LocalTensor<float> RadiusSortGP(RadiusCsrUB &u, const LocalTensor<float> &sf,
                                                  const LocalTensor<uint32_t> &idx, uint32_t n) {''',
            '''template <int DD>
__aicore__ inline LocalTensor<float> RadiusSortGP(RadiusCsrUB<DD> &u, const LocalTensor<float> &sf,
                                                  const LocalTensor<uint32_t> &idx, uint32_t n) {''')
    t = rep(t, '''    const uint32_t nb = n / 32u;                       // 32-lane \u5757\u6570, \u5c5e\u4e8e [2, 32]
    Sort32(u.spA, sf, idx, (int32_t)nb);
    PipeBarrier<PIPE_V>();
    int32_t rl[32];''',
            '''    const uint32_t nb = n / 32u;                       // 32-lane \u5757\u6570, \u5c5e\u4e8e [2, 64]
    //   [v2045] `Sort32` \u7684 repeat \u4e0a\u9650\u53d6\u4fdd\u5b88\u503c 32\uff1anb > 32 \u65f6\u62c6\u6210\u591a\u53d1
    //   \uff08\u5404 32 \u5757\u72ec\u7acb\u6392\u5e8f\uff0c\u4e0e\u4e00\u6b21\u505a\u5b8c\u8bed\u4e49\u76f8\u540c\uff09\u3002nb <= 32 \u65f6\u8d70\u539f\u8def\u3002
    if (nb <= 32u) {
        Sort32(u.spA, sf, idx, (int32_t)nb);
        PipeBarrier<PIPE_V>();
    } else {
        for (uint32_t b0 = 0; b0 < nb; b0 += 32u) {
            const uint32_t bi = (nb - b0 < 32u) ? (nb - b0) : 32u;
            Sort32(u.spA[b0 * 64u], sf[b0 * 32u], idx[b0 * 32u], (int32_t)bi);
            PipeBarrier<PIPE_V>();
        }
    }
    int32_t rl[64];''')
    t = rep(t, '        int32_t nl2[32];', '        int32_t nl2[64];')

    # ---- RadiusSortPoolG \u4f53
    NEW_POOLBODY = u"""    //   sf = -j - 1e30*(j<0)\uff1a`-j` => "\u964d\u5e8f"\u7b49\u4ef7\u4e8e "j \u5347\u5e8f"\uff1b`j == -1` \u7684\u586b\u5145\u69fd\u88ab\u7f5a\u5230\u6c60\u5c3e
    Muls(u.dd, u.ppj, -1.0f, n);
    Maxs(u.tmp, u.dd, 0.0f, n);
    Mins(u.tmp, u.tmp, 1.0f, n);
    Muls(u.tmp, u.tmp, 1.0e30f, n);
    Sub(u.dd, u.dd, u.tmp, n);
    PipeBarrier<PIPE_V>();
    LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, sramp.ReinterpretCast<uint32_t>(), n);
    //   \u53d6 payload\uff08\u6392\u540e lane \u53f7\uff09-> \u539f\u5730\u6298\u6210 float \u5b57\u8282\u504f\u79fb\uff08int32 `Add` \u4e24\u6b21\uff09
    Gather(u.hits, res.ReinterpretCast<int32_t>(), off8.ReinterpretCast<uint32_t>(), pbase, n);
    PipeBarrier<PIPE_V>();
    Add(u.hits, u.hits, u.hits, n);          // 2p
    Add(u.hits, u.hits, u.hits, n);          // 4p
    PipeBarrier<PIPE_V>();
    //   [v2045] \u56db\u4e2a\u5e73\u9762**\u9010\u4e2a**\u91cd\u6392\uff08\u5355\u7f13\u51b2 `u.tmp` \u590d\u7528\uff09\uff1av2043 \u5e76\u884c\u7248\u8981 4 \u5757 n-lane
    //   \u7f13\u51b2\uff0c\u5176\u4e2d `qAcc`\uff08ccap\uff09\u4e0e `raw`\uff083*pblk=1536\uff09\u5728 `n > 1024` \u7684\u6c60\u4e0a\u4f1a\u8d8a\u754c\u5199
    //   \u21d2 \u5347\u7ea7 1 \u628a al64 \u62ec\u5230 2048 \u540e\u5fc5\u987b\u6362\u6210\u5355\u7f13\u51b2\u7248\u3002\u64cd\u4f5c\u6570\u76f8\u540c\uff08\u5404 4 \u6761 Gather+Adds\uff09\u3002
    Gather(u.tmp, u.ppx, u.hits.ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppx, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_V>();
    Gather(u.tmp, u.ppy, u.hits.ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppy, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_V>();
    if (DD == 3) {
        Gather(u.tmp, u.ppz, u.hits.ReinterpretCast<uint32_t>(), 0u, n);
        PipeBarrier<PIPE_V>();
        Adds(u.ppz, u.tmp, 0.0f, n);
        PipeBarrier<PIPE_V>();
    }
    Gather(u.tmp, u.ppj, u.hits.ReinterpretCast<uint32_t>(), 0u, n);
    PipeBarrier<PIPE_V>();
    Adds(u.ppj, u.tmp, 0.0f, n);
    PipeBarrier<PIPE_ALL>();
}"""
    t = span(t, '    //   sf = -j - 1e30*(j<0)', '    if (DD == 3) { Adds(u.ppz, u.raw, 0.0f, n); }\n    PipeBarrier<PIPE_ALL>();\n}',
             NEW_POOLBODY, 'poolg')

    # ---- RadiusSortCalib \u6574\u4f53
    NEW_CALIB = u"""// \u6392\u6c60\u786c\u4ef6\u81ea\u68c0\uff08fail-closed\uff09\uff1a\u8fd4\u56de**\u53ef\u4fe1\u7684\u6700\u5927\u6392\u5e8f\u957f\u5ea6**\uff080 / 256 / 1024 / 2048\uff09\u3002
//   \u7b2c\u4e00\u6bb5\uff1a\u8840\u7edf\u7684 256-lane \u5b9a\u957f\u8def\u5f84\uff08`RadiusSort256`\uff09\uff0c\u9010\u69fd\u6838\u5bf9 payload \u5e8f\u5217 262,261,...,7 => \u6807\u5b9a `pbase`\u3002
//   \u7b2c\u4e8c\u6bb5\uff1a\u751f\u4ea7\u7528\u7684**\u901a\u7528\u5f52\u5e76\u6811**\u5728 nb=3\uff08\u4f59\u6570 3 \u8def\u6536\u5c3e\uff09\u4e0e nb=32\uff08\u4e09\u7ea7\u5b9a\u957f\uff09\u4e0a\u5404\u8dd1\u4e00\u904d\u3002
//   \u7b2c\u4e09\u6bb5 [v2045]\uff1a**\u4ec5 DD==3** \u8ffd\u52a0 nb=54 \u817f \u2014\u2014 `54 = 13*4 + 2`\uff0c\u5373"\u4e24\u7ea7\u4e4b\u540e\u4ecd\u6709\u4e00\u6bb5 2 \u8def\u6536\u5c3e + \u5404\u7ea7 run
//     \u957f\u4e0d\u7b49"\uff08L1 \u51fa 13x128 + 1x64\uff0cL2 \u51fa 3x512 + 1x192\uff09\u21d2 \u4e13\u95e8\u6293"\u4e0d\u7b49\u957f 2 \u8def\u6536\u5c3e"\u7684\u9519\u4f4d\uff1b
//     \u8fd9\u6b63\u662f c5 `al64 \u2248 1728` \u7684\u771f\u5b9e\u7ed3\u6784\uff08\u6240\u4ee5\u5b83\u4e0d\u662f\u201c\u591a\u4f59\u4e00\u6761\u201d\uff09\u3002
//   \u4efb\u4e00\u6bb5\u4e0d\u7b26 => \u964d\u7ea7\uff082048->1024->256->0\uff09\uff0c\u7edd\u4e0d\u653e\u884c\u672a\u9a8c\u8bc1\u7684\u7ed3\u6784\u3002
//   \u4ee3\u4ef7\uff1a\u9010 lane \u6807\u91cf\u6838\u5bf9\u662f UB \u6807\u91cf\u8bfb\uff087.4 cycle/\u6b21\uff09\u21d2 1728 \u817f\u53ea\u6309 32 \u6b65\u957f\u62bd\u68c0\uff08\u8986\u76d6\u6bcf\u6761 32-lane
//   run \u8fb9\u754c\uff09+ \u672b 32 lane \u5168\u67e5\uff08\u4e13\u6293 2 \u8def\u6536\u5c3e\u9519\u4f4d\uff09\uff0c\u7ea6 170 \u6b21\u6807\u91cf\u8bfb\uff0c\u4e0d\u5230\u4e00\u67e5\u8be2\u7684\u4ef7\u3002
template <int DD>
__aicore__ inline int32_t RadiusSortCalib(RadiusCsrUB<DD> &u, uint32_t &pbase,
                                          const LocalTensor<int32_t> &sramp,
                                          const LocalTensor<int32_t> &off8) {
    Cast(u.dd, sramp, RoundMode::CAST_NONE, 256u);       // score = +i
    Adds(u.qTot, sramp, (int32_t)7, 256u);               // payload = i + 7
    PipeBarrier<PIPE_V>();
    RadiusSort256<DD>(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
    const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();
    if (u.spA.GetValue(0u) == 255.0f && pi.GetValue(1u) == 262) { pbase = 4u; }
    else if (pi.GetValue(0u) == 262 && u.spA.GetValue(1u) == 255.0f) { pbase = 0u; }
    else { return 0; }
    const uint32_t lo = (pbase == 4u) ? 1u : 0u;
    for (int32_t s = 0; s < 256; ++s) {
        if (pi.GetValue((uint32_t)(2 * s) + lo) != 262 - s) { return 0; }
    }
    const int32_t nleg = (DD == 3) ? 3 : 2;
    for (int32_t pass = 0; pass < nleg; ++pass) {
        const uint32_t nn = (pass == 0) ? 96u : ((pass == 1) ? 1024u : 1728u);
        Cast(u.dd, sramp, RoundMode::CAST_NONE, nn);
        Adds(u.hits, sramp, (int32_t)7, nn);             // [v2045] payload \u843d `hits`\uff08`pcap` \u69fd\uff0c1728 \u4e5f\u591f\uff09
        PipeBarrier<PIPE_V>();
        LocalTensor<float> res = RadiusSortGP<DD>(u, u.dd, u.hits.ReinterpretCast<uint32_t>(), nn);
        SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
        const LocalTensor<int32_t> ri = res.ReinterpretCast<int32_t>();
        const uint32_t stp = (nn > 256u) ? 32u : 1u;
        const uint32_t slo = 1u - lo;                      // 8 B \u5bf9\u91cc score \u6240\u5728\u7684 4 B \u69fd
        int32_t bad = 0;
        for (uint32_t s = 0; s < nn; s += stp) {
            if (res.GetValue(2u * s + slo) != (float)(int32_t)(nn - 1u - s)) { bad = 1; break; }
            if (ri.GetValue(2u * s + lo) != (int32_t)(nn + 6u - s)) { bad = 1; break; }
        }
        if (bad == 0 && nn == 1728u) {                     // \u4e0d\u7b49\u957f\u6536\u5c3e\uff1a\u672b 32 lane \u9010\u69fd\u590d\u6838
            for (uint32_t s = nn - 32u; s < nn; ++s) {
                if (res.GetValue(2u * s + slo) != (float)(int32_t)(nn - 1u - s)) { bad = 1; break; }
                if (ri.GetValue(2u * s + lo) != (int32_t)(nn + 6u - s)) { bad = 1; break; }
            }
        }
        if (bad != 0) { return (nn <= 1024u) ? 256 : 1024; }
    }
    return (DD == 3) ? 2048 : 1024;
}"""
    t = span(t, '// \u6392\u6c60\u786c\u4ef6\u81ea\u68c0\uff08fail-closed\uff09', '    return 1024;\n}', NEW_CALIB, 'calib')

    # =========================================================== (5) \u6d41\u6c34\u7ebf\u5b9e\u4f8b
    t = rep(t, '    RadiusCsrUB u;', '    RadiusCsrUB<DD> u;')

    # ---- spOK \u95e8 + \u5c0f\u8868/\u81ea\u68c0\u8c03\u7528
    t = rep(t, """            bool spOK = (qn >= 2) && (real >= 64) && (al64 <= 1024);
            if (spOK) {
                if (!spTab) {
                    spTab = true;
                    RadiusSortTabs(u.cMy, u.qMy);
                    spNmax = RadiusSortCalib(u, spPbase, u.cMy, u.qMy);
                    spCal = (spNmax > 0);
                }
                spOK = spCal && (al64 <= spNmax);
            }""",
            """            //   [v2045 \u00b7 \u5347\u7ea7 1] \u6392\u6c60\u957f\u5ea6\u4e0a\u9650\u4ece\u5199\u6b7b\u7684 1024 \u6362\u6210**\u6bcf\u5b9e\u4f8b\u7684 `nmax`**
            //   \uff08DD==2:1024 / DD==3:2048\uff09\u3002c5 \u7684 `al64 \u2248 1728` \u5728 DD==3 \u5b9e\u4f8b\u91cc\u56e0\u6b64\u7b2c\u4e00\u6b21\u771f\u6b63\u8fdb\u6c60
            //   \uff08\u6b64\u524d\u88ab `al64 <= 1024` \u6574\u683c\u6321\u6b7b\uff0c\u4e00\u76f4\u8dd1\u6807\u91cf\u63d2\u5165\u6392\u5e8f\uff09\u3002
            bool spOK = (qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax);
            if (spOK) {
                if (!spTab) {
                    spTab = true;
                    RadiusSortTabs(u.sramp, u.off8, (int32_t)RadiusCsrUB<DD>::nmax);
                    spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8);
                    spCal = (spNmax > 0);
                }
                spOK = spCal && (al64 <= spNmax);
            }""")

    t = rep(t, '            if (spOK) { RadiusSortPoolG<DD>(u, spPbase, al, u.cMy, u.qMy); }   // [v2041] \u4efb\u610f\u957f\u5ea6\u6574\u6c60\u6392\u597d',
            '            if (spOK) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] \u4efb\u610f\u957f\u5ea6\u6574\u6c60\u6392\u597d')

    # ---- TbB / nb \u94b3\u4f4d
    t = rep(t, """                const int32_t as = (int32_t)((al + 255u) & ~255u);
                int32_t TbB = 4096 / (as > 0 ? as : 256);
                if (TbB > 4) { TbB = 4; }
                if (TbB < 1) { TbB = 1; }""",
            """                const int32_t as = (int32_t)((al + 255u) & ~255u);
                //   [v2045] lane \u9884\u7b97\u6539\u6210**\u672c\u5b9e\u4f8b\u7684 `pcap`**\uff1aDD==2 \u4ecd\u662f 4096 \u21d2 c4 \u9010\u4f4d\u4e0d\u53d8\uff1b
                //   DD==3 \u662f 3072\u800c `al` \u53ef\u5230 2048 \u21d2 `TbB` \u81ea\u964d\uff0c`w = nb*as <= pcap` \u6052\u6210\u7acb\u3002
                const int32_t laneB = (int32_t)RadiusCsrUB<DD>::pcap;
                int32_t TbB = laneB / (as > 0 ? as : 256);
                if (TbB > 4) { TbB = 4; }
                if (TbB < 1) { TbB = 1; }
                //   [v2045 \u00b7 \u5347\u7ea7 2] `o1` \u5199\u56de\u6574\u6279\u5316\u7684\u5bb9\u91cf\u95f8\uff1a`row64` = `hits` \u7684 int64 \u89c6\u56fe
                //   \u53ea\u6709 `pcap/2` \u69fd\uff08DD==2:2048 / DD==3:1536\uff09\uff0c\u4e14 `row32` \u53ea\u6709 2048 lane
                //   \u21d2 `rowB = min(nb, pcap/2/kk8)`\uff0c\u62ec\u4f4f\u4e86\u6279\u5185\u67e5\u8be2\u6570\uff08\u4e0d\u591f\u5c31\u9000\u56de\u5c0f\u6279\uff09\u3002
                int32_t rowBo = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBo < 1) { rowBo = 1; }""")

    t = rep(t, """                while (q < qm) {
                    const int32_t nb = ((qm - q) >= TbB) ? TbB : 1;
                    const int32_t w = nb * as;""",
            """                while (q < qm) {
                    int32_t nb = ((qm - q) >= TbB) ? TbB : 1;
                    if (nb > rowBo) { nb = rowBo; }
                    if (nb < 1) { nb = 1; }
                    const int32_t w = nb * as;""")

    # ---- \u9636\u6bb5 5 \u4e3b\u5206\u652f\u7684 tq \u5faa\u73af\uff08\u5347\u7ea7 2 \u5185\u6838\uff09
    NEW_TQ = u"""                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    // ===== [v2045 \u00b7 \u5347\u7ea7 2] `o1` \u5199\u56de**\u6574\u6279\u5316** =====
                    //   \u8840\u7edf\uff08v2023..v2043\uff09\u662f\u300c\u9010\u67e5\u8be2 1 \u6b21 `Duplicate` + 1 \u6b21 `Cast` + 1 \u6b21
                    //   `DataCopyPad` + \u5f53\u573a `MTE3_V` \u7b49\u5f85\u300d\u21d2 c4 \u6bcf\u6838 640 \u6761\u67e5\u8be2\u5c31\u662f 640 \u6b21
                    //   \u4e32\u884c\u5f80\u8fd4\u3002\u73b0\u5728\uff1a\u6279\u9996\u4e00\u6b21 `Duplicate` \u94fa\u6ee1\u6574\u6279 `nb*kk8` \u4e2a -1\uff1b
                    //   \u6279\u5185\u5404\u67e5\u8be2\u53ea\u5199\u81ea\u5df1\u90a3\u4e00\u6bb5 `row32[tq*kk8]`\uff08`tq*kk8*4 B` \u662f 32 B
                    //   \u6574\u6570\u500d \u21d2 \u843d\u70b9\u5bf9\u9f50\uff09\uff1b\u6279\u5c3e**\u4e00\u6b21** `Cast`(int32->int64) + **\u4e00\u6b21**
                    //   `V_MTE3` + `nb` \u6761 `DataCopyPad` + **\u4e00\u6b21** `MTE3_V`\u3002\u6bcf\u6279\u7684\u663e\u5f0f\u7b49\u5f85\u4ece
                    //   `2*nb` \u6b21\u964d\u5230 2 \u6b21\uff1b`pCN` \u7684\u6807\u91cf GM \u5b58\u4fdd\u7559\u5728\u6279\u5185\uff08\u5b83\u4e0d\u662f\u5c4f\u969c\uff09\u3002
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                    uint64_t nh = 0;
                    GatherMask(u.hits, u.ppj.ReinterpretCast<int32_t>(),
                               u.msk.ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
                               true, al, {1, 1, 0, 0}, nh);
                    PipeBarrier<PIPE_ALL>();
                    // \u6574\u884c\u5199\u56de `o1`\uff1a\u8d77\u70b9 = \u672c\u6279\u7b2c `tq` \u884c\uff08`row32[tq*kk8]`\uff09
                    LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
                    const int32_t nhx = (int32_t)nh;
                    int32_t cnt = 0;
                    if (spOK) {
                        //   \u6392\u8fc7\u6c60 \u21d2 `hits[0, nhx)` \u5df2\u662f **j \u5347\u5e8f**\uff08`GatherMask` \u4fdd\u5e8f\uff09
                        //   \u21d2 first-K = "\u5347\u5e8f\u524d K \u4e2a" \u21d2 \u6574\u6bb5 `Cast` \u6210 int32 \u884c\u5373\u53ef\u3002
                        cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;
                        const int32_t nc8 = (cnt + 7) & ~7;
                        Cast(rw, u.hits.ReinterpretCast<float>(), RoundMode::CAST_NONE, (uint32_t)nc8);
                        // \u540c\u65cf V->S \u7ea2\u7ebf\uff1a`Cast`(V) \u521a\u5199\u8fc7 `rw[0,nc8)`\uff0c\u4e0b\u9762\u6807\u91cf\u6539\u540c\u4e00\u6bb5 \u21d2 \u5fc5\u987b\u7b49\u3002
                        SetFlag<HardEvent::V_S>(0);
                        WaitFlag<HardEvent::V_S>(0);
                        //   `[cnt, nc8)` \u53ef\u80fd\u662f `GatherMask` 32 B \u7c92\u5ea6\u7684\u6b8b\u6e23 \u21d2 \u9010\u69fd\u590d\u586b -1\uff08<= 7 \u6b21\uff09
                        for (int32_t t = cnt; t < nc8; ++t) { rw.SetValue((uint32_t)t, (int32_t)-1); }
                    } else {
                    for (int32_t t = 0; t < nhx; ++t) {
                        const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
                        if (a.ignSame && (int64_t)jj == qi) { continue; }
                        if (cnt >= (int32_t)kk) {
                            // \u5df2\u6ee1 K\uff1a\u53ea\u4e0e\u5f53\u524d\u672b\u4f4d\u6bd4\u8f83\uff08j \u5e8f\u8fd1\u4f3c\u968f\u673a \u21d2 \u7edd\u5927\u591a\u6570\u547d\u4e2d\u6b62\u6b65\u4e8e\u6b64\uff09
                            if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
                            int32_t p = (int32_t)kk - 1;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                        } else {
                            int32_t p = cnt;
                            while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
                                rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
                                --p;
                            }
                            rw.SetValue((uint32_t)p, jj);
                            ++cnt;
                        }
                    }
                    }
                    pCN[(uint32_t)qi] = (float)(int32_t)cnt;
                    }   // tq
                    // ---- \u6279\u5c3e\uff1a\u4e00\u6b21 `Cast` + \u4e00\u6b21 `V_MTE3` + nb \u6761 DMA + \u4e00\u6b21 `MTE3_V` ----
                    PipeBarrier<PIPE_ALL>();          // S \u5199 `rw` / V \u5199 `row32` -> V `Cast` \u8bfb
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    //   `Cast`(V) -> `DataCopyPad`(MTE3) \u8de8\u961f\u5217\uff0c`PIPE_V` \u7ba1\u4e0d\u5230 \u21d2 \u5bc6\u5207 V_MTE3 \u4e8b\u4ef6\u5bf9
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(q + tq));
                        DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(tq * kk8)],
                                    {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                    }
                    //   `row64` \u662f `u.hits` \u7684 int64 \u89c6\u56fe \u21d2 \u4e0b\u4e00\u6279\u7684 `GatherMask` \u524d\u5fc5\u987b\u7b49 MTE3 \u8bfb\u5b8c
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                    q += nb;"""
    t = span(t, '                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);',
             '                    q += nb;', NEW_TQ, 'tq-loop')
    # \u6279\u9996\u4e00\u6b21 Duplicate\uff1a\u63d2\u5728 CompareScalar \u4e4b\u540e\u7684\u7b2c\u4e00\u4e2a PipeBarrier \u540e
    t = rep(t, """                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    // ===== [v2045 \u00b7 \u5347\u7ea7 2]""",
            """                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    //   \u6279\u9996\u4e00\u6b21\u94fa\u6ee1 -1\uff08\u6279\u5185\u6bcf\u884c\u53ea\u8986\u5199 `[0, cnt)` \u6216 `[0, nc8)`\uff09
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    // ===== [v2045 \u00b7 \u5347\u7ea7 2]""")

    # ---- \u7a7a\u683c\u5206\u652f\uff08\u5347\u7ea7 2 \u540c\u6b3e\uff09
    NEW_EMPTY = u"""                //   [v2045 \u00b7 \u5347\u7ea7 2] \u6574\u6279\uff1a`Duplicate` \u4e00\u6b21\u94fa `nb*kk8` \u4e2a -1 -> \u4e00\u6b21 `Cast`
                //   -> `nb` \u6761 DMA -> \u4e00\u6b21 `MTE3_V`\uff08\u8840\u7edf\u662f\u9010\u67e5\u8be2 4 \u6b65\u5404\u4e00\u6b21\uff09\u3002
                int32_t rowBe = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
                if (rowBe < 1) { rowBe = 1; }
                for (int32_t t0 = 0; t0 < qm; t0 += rowBe) {
                    int32_t nb = qm - t0; if (nb > rowBe) { nb = rowBe; }
                    Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    Cast(u.row64(), u.row32, RoundMode::CAST_NONE, (uint32_t)(nb * kk8));
                    PipeBarrier<PIPE_V>();
                    SetFlag<HardEvent::V_MTE3>(0);
                    WaitFlag<HardEvent::V_MTE3>(0);
                    for (int32_t t = 0; t < nb; ++t) {
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)(t0 + t));
                        DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],
                                    {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
                        pCN[(uint32_t)qi] = 0.0f;
                    }
                    SetFlag<HardEvent::MTE3_V>(0);
                    WaitFlag<HardEvent::MTE3_V>(0);
                }"""
    t = span(t, '                for (int32_t q = 0; q < qm; ++q) {\n                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);\n                    const int64_t slot = qi * kk;\n                    // [v2023] \u6574\u884c -1',
             '                    pCN[(uint32_t)qi] = 0.0f;\n                }', NEW_EMPTY, 'empty-branch')

    # ---- \u9636\u6bb5 6 \u7684 rowB\uff08\u540c\u4e00\u4e2a int64 \u89c6\u56fe\u5bb9\u91cf\uff09
    t = rep(t, '    const int32_t rowB = (int32_t)(2048 / kk8);          // kk8 \u2208 [256,2048] \u21d2 rowB \u2208 [1,8]',
            '''    //   [v2045] \u4e0e\u5347\u7ea7 2 \u540c\u4e00\u4e2a\u5bb9\u91cf\u95f8\uff1a`row64` = `hits` \u7684 int64 \u89c6\u56fe = `pcap/2` \u69fd
    //   \uff08DD==2:2048 / DD==3:1536\uff09\u21d2 `rowB = pcap/2/kk8`\uff1bDD==2 \u4ee3\u5165\u540e\u4e0e v2043 \u7684 `2048/kk8` \u76f8\u7b49\u3002
    int32_t rowB = (int32_t)(((int32_t)RadiusCsrUB<DD>::pcap / 2) / kk8);
    if (rowB < 1) { rowB = 1; }''')

    # =========================================================== (6) \u5168\u5c40\u6a21\u677f\u5316\u6536\u5c3e
    t = t.replace('RadiusCsrUB::', 'RadiusCsrUB<DD>::')
    t = t.replace('RadiusCsrUB &u', 'RadiusCsrUB<DD> &u')
    #   `u` \u73b0\u5728\u662f**\u4f9d\u8d56\u7c7b\u578b** `RadiusCsrUB<DD>` \u21d2 \u5bf9\u5b83\u7684\u6210\u5458\u6a21\u677f\u8c03\u7528
    #   \uff08`LocalTensor::ReinterpretCast<T>`\uff09\u5fc5\u987b\u5199 `.template`\uff0c\u5426\u5219\u8bed\u6cd5\u4e0a\u88ab\u5f53\u4f5c\u6bd4\u8f83\u8fd0\u7b97\u7b26\u3002
    #   \u5bf9\u975e\u4f9d\u8d56\u5bf9\u8c61\u5199 `.template` \u4e5f\u662f\u5408\u6cd5 C++ \u21d2 \u5168\u6587\u7edf\u4e00\u52a0\uff0c\u4e0d\u7559\u4e00\u5904\u6f0f\u7f51\u3002
    t = t.replace('.ReinterpretCast<', '.template ReinterpretCast<')
    if 'RadiusC6UbXBand' in t or 'RadiusXb' in t:
        raise SystemExit('\u6b8b\u7559 c6 \u81c2\u7b26\u53f7')
    if 'RadiusCsrUB::' in t:
        raise SystemExit('\u6b8b\u7559\u672a\u6a21\u677f\u5316\u7684 RadiusCsrUB::')
    if 'int32_t TbB = 4096' in t:
        raise SystemExit('TbB \u672a\u6362')
    if 'static_assert(169472 + 3 * 512 * 2 <= 192512' in t:
        raise SystemExit('\u65e7 static_assert \u672a\u5220')
    # \u7ea2\u7ebf\uff1a\u7981 `(float)(<\u65e0\u7b26\u53f7\u8868\u8fbe\u5f0f>)`
    if '(float)(2u * s' in t:
        raise SystemExit('unsigned->float')

    # =========================================================== \u5199\u5305
    #   \u6ce8\u610f\uff1a\u4e0d\u80fd `rmtree(DST)`\uff08\u4f1a\u628a\u624b\u5199\u7684 NOTES.md \u4e00\u8d77\u5220\u6389\uff0c\u66fe\u5bfc\u81f4 prefire C1 BLOCK\uff09
    for d in ('op_kernel', 'op_host'):
        if os.path.isdir(os.path.join(DST, d)):
            os.remove(os.path.join(DST, d, 'radius.cpp')) if os.path.isfile(os.path.join(DST, d, 'radius.cpp')) else None
        os.makedirs(os.path.join(DST, d), exist_ok=True)
    with io.open(os.path.join(DST, 'op_kernel', 'radius.cpp'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        shutil.copyfile(os.path.join(SRC, rel), os.path.join(DST, rel))

    rows = []
    for rel in ('op_kernel/radius.cpp', 'op_host/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        p = os.path.join(DST, rel)
        b = io.open(p, 'rb').read()
        rows.append((rel, len(b), hashlib.md5(b).hexdigest().upper(), b.count(b'\r\n')))
    tot = sum(r[1] for r in rows)
    print('v2045-csr-v4  generated')
    for rel, n, m, c in rows:
        print('  %-34s %7d B  md5 %s  crlf %d' % (rel, n, m, c))
    print('  TOTAL %d B  (limit 388000)  kernel %d -> %d B (%+d)' % (tot, n0, rows[0][1], rows[0][1] - n0))
    if tot >= 388000:
        raise SystemExit('TOTAL \u8d85 388000 B')
    for rel, n, m, c in rows:
        if c != 0:
            raise SystemExit('%s CRLF=%d' % (rel, c))
    return 0


if __name__ == '__main__':
    sys.exit(main())
