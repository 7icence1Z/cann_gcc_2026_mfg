# -*- coding: utf-8 -*-
# [v2174] 把 ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp 的阶段 2/4 格号
#        从「3 张 float 平面 + 逐点标量加权」改成「int32 向量整数阶梯（Horner）+ 逐点 1 次标量读」。
#   所有锚点逐字来自 v2136-c2-thin-unlock（父包），每处 old 必须**恰好出现一次**，否则脚本直接报错退出。
import io
import sys

P = 'ops/radius/v2174-add-i32-cid/op_kernel/radius.cpp'

src = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in src, 'CRLF in source'
orig_len = len(src)
hits = []


def rep(tag, old, new):
    global src
    n = src.count(old)
    if n != 1:
        sys.exit('ANCHOR %s matched %d times (want 1)' % (tag, n))
    src = src.replace(old, new, 1)
    hits.append(tag)


# ---------------------------------------------------------------- 1) 结构体常量
rep('ub-end', """    static constexpr int ubEnd    = (DD == 2) ? 188928 : (oSB + spcap * 4);
""", """    // ===== [v2174 \u00b7 \u552f\u4e00\u53d8\u91cf] \u683c\u53f7\u6574\u6570\u9636\u68af\u7684 5 \u5f20 int32 \u5de5\u4f5c\u5e73\u9762\uff08\u6bcf\u5f20 `pblk` lane = 2048 B\uff09=====
    //   `DD==2`\uff1a`ppz`\uff08[oPZ, oPJ) = 16 KB\uff09\u5728 `D=2` \u5168\u7a0b\u662f**\u6b7b\u533a** \u2014\u2014 `RadiusCsrCidPlanesF` \u53ea\u6709
    //     `if (DDv == 3)` \u624d\u5199 `pz`\uff1b`hblk`\uff088*1024 float @ oPX\uff09\u53c8\u6b63\u597d\u6b62\u4e8e `oPZ`
    //     \u21d2 \u672c\u5305\u7684 `DD==2` \u96f6 UB \u589e\u91cf\uff08`ubEnd` \u4ecd 188 928\uff09\u3002
    //   `DD==3`\uff1a`ppz` \u662f\u771f\u5e73\u9762\uff08z \u683c\u5750\u6807\u5e73\u9762\uff09\u21d2 \u53ea\u80fd\u8ffd\u52a0\u5728\u65e7 `ubEnd`\uff08181 280\uff09\u4e4b\u540e\uff1a
    //     +10 240 B \u21d2 191 520 B <= 192 512 B\uff08\u4ecd\u5728\u672c\u6587\u4ef6 `188*1024` \u81ea\u5f8b\u7ebf\u5185\uff09\u3002
    static constexpr int cidIOff  = (DD == 2) ? oPZ : (oSB + spcap * 4);
    static constexpr int ubEnd    = (DD == 2) ? 188928 : (cidIOff + 5 * pblk * 4);
""")

# ---------------------------------------------------------------- 2) 结构体成员
rep('members', """    LocalTensor<float>    hblk {TPosition::VECCALC, oPX, 8 * 1024};
""", """    LocalTensor<float>    hblk {TPosition::VECCALC, oPX, 8 * 1024};
    // ===== [v2174] \u683c\u53f7\u6574\u6570\u9636\u68af\u5de5\u4f5c\u533a\uff1a`cidA` = \u4ea7\u51fa\u5e73\u9762\uff1b`cidD/cidE` \u5f53\u52a0\u500d\u4e2d\u8f6c ====
    LocalTensor<int32_t>  cidA {TPosition::VECCALC, cidIOff, pblk};
    LocalTensor<int32_t>  cidB {TPosition::VECCALC, cidIOff +     pblk * 4, pblk};
    LocalTensor<int32_t>  cidC {TPosition::VECCALC, cidIOff + 2 * pblk * 4, pblk};
    LocalTensor<int32_t>  cidD {TPosition::VECCALC, cidIOff + 3 * pblk * 4, pblk};
    LocalTensor<int32_t>  cidE {TPosition::VECCALC, cidIOff + 4 * pblk * 4, pblk};
""")

# ---------------------------------------------------------------- 3) 静态断言
rep('asserts', """static_assert(RadiusCsrUB<3>::oPX + 8 * 1024 * 4 <= RadiusCsrUB<3>::oPJ + RadiusCsrUB<3>::pcap * 4,
              "v2112 DD==3 hblk aliases ppx..ppj only");
""", """static_assert(RadiusCsrUB<3>::oPX + 8 * 1024 * 4 <= RadiusCsrUB<3>::oPJ + RadiusCsrUB<3>::pcap * 4,
              "v2112 DD==3 hblk aliases ppx..ppj only");
static_assert(RadiusCsrUB<2>::cidIOff == RadiusCsrUB<2>::oPZ,
              "v2174 DD==2 cid int planes must alias the dead ppz window");
static_assert(RadiusCsrUB<2>::cidIOff + 5 * RadiusCsrUB<2>::pblk * 4 <= RadiusCsrUB<2>::oPJ,
              "v2174 DD==2 cid int planes must stay inside [oPZ, oPJ)");
static_assert(RadiusCsrUB<3>::cidIOff >= RadiusCsrUB<3>::oSB + RadiusCsrUB<3>::spcap * 4,
              "v2174 DD==3 cid int planes start past the v2112 UB end");
static_assert(RadiusCsrUB<3>::ubEnd <= 192512, "v2174 DD==3 csr UB end");
""")

# ---------------------------------------------------------------- 4) 两个新助手（插在 RadiusCsrPrefixVec 之前）
HELPER = """// ===== [v2174 \u00b7 \u552f\u4e00\u53d8\u91cf] \u683c\u53f7\u6574\u6570\u9636\u68af\uff1a`cid = cx + (cy + cz*gy)*gx` =====
//   \u65e7\u8def\uff08v2136\uff09\uff1a`RadiusCsrCidPlanesF` \u4ea7 3 \u5f20 float \u5e73\u9762\uff0c\u7136\u540e**\u9010\u70b9\u6807\u91cf**\u7b97
//     `(int32_t)px + (int32_t)py*gx + ((DD==3) ? (int32_t)pz*gxy : 0)`
//     \u21d2 \u6bcf\u70b9 3 \u6b21 UB \u6807\u91cf\u8bfb + 2 \u6b21 int \u4e58 + 3 \u6b21 float\u2192int \u622a\u65ad\uff08\u5224\u9898\u673a\u8bfb\u6570\u62c6\u51fa
//     \u7ea6 14.8 cycle/\u70b9\uff0cc5 \u4e0a\u5360 194 \u00b5s \u7684 44%\uff09\u3002
//   \u65b0\u8def\uff1a\u300c\u622a\u65ad + \u52a0\u6743\u300d\u6574\u4f53\u642c\u8fdb\u5411\u91cf\u57df\uff0c\u6807\u91cf\u4fa7\u6bcf\u70b9\u53ea\u5269 **1 \u6b21 UB \u6807\u91cf\u8bfb**\u3002
//   \u6052\u7b49\u6027\uff1a`cx,cy,cz` \u5c31\u662f `RadiusCsrCid`\uff08\u672c\u6587\u4ef6 L3757\uff09\u91cc\u7684 `(int32_t)` \u622a\u65ad\u503c\uff0c`gx,gy,gxy` \u662f UB \u6807\u91cf\u5e38\u91cf\uff1b
//     Horner \u5c55\u5f00 `cx + (cy + cz*gy)*gx = cx + cy*gx + cz*gx*gy` \u5728\u6574\u6570\u57df**\u9010\u4f4d\u6052\u7b49**\uff08\u65e0\u820d\u5165\u3001\u65e0\u6ea2\u51fa\uff1a
//     \u5224\u9898\u5916\u5f62 `gn <= 13` \u21d2 \u4e0a\u754c `12 + 12*12 + 13*144 = 2028`\uff1b\u5355\u6d4b\u626b\u5230 `gn <= 32` \u4e5f\u53ea 32 767\uff09\u3002
//   \u53ea\u7528\u4e24\u79cd**\u672c\u4ed3\u771f\u673a\u5df2\u6709\u5148\u4f8b**\u7684\u539f\u8bed\uff1a
//     \u2460 `Add / Adds <int32_t>`\uff1a\u672c\u6587\u4ef6 `RadiusCsrGatherTab`\uff08L3779-3782\uff0c8/8 Pass\uff09\u4e0e L4495\uff1b
//     \u2461 `Cast(float -> int32_t, RoundMode::CAST_FLOOR)`\uff1a
//        `refs/others/code/op_kernel/pinv_dsl_window.h` L1498/L1585 \u662f\u540c\u5e73\u53f0**\u771f\u5b9e\u63d0\u4ea4**\u91cc\u7684
//        `AscendC::Cast(integers[0], carry[0], RoundMode::CAST_FLOOR, 2048)`\uff08dst `int` = int32 / src `float`\uff09\uff1b
//        \u5b98\u65b9 Atlas A2 \u652f\u6301\u8868\uff08`FACTS.md` \u00a739.2\uff09\u4e5f\u660e\u5217 `float -> int32_t` \u652f\u6301 `FLOOR`\u3002
//        `FLOOR` \u4e0e\u6807\u91cf\u94fe\u7684 `(int32_t)` \u5728\u6b64**\u9010\u70b9\u540c\u503c**\uff1a\u5e73\u9762\u5728 `Maxs(0)` \u4e4b\u540e\u6052 `>= 0`
//        \uff08NaN \u4e0d\u53ef\u80fd\uff1a\u53ea\u6709\u6709\u9650\u5750\u6807\u4e0e\u6709\u9650\u6b63 `iv`\uff09\u21d2 \u5411\u4e0b\u53d6\u6574 == \u5411\u96f6\u622a\u65ad\u3002
//   **\u4e0d\u7528** `Muls<int32_t>`\uff08v365 RE\uff09\u4e0e `Cast(int32 -> float)`\uff08v371 RE\uff09\uff0c\u89c1 `AGENTS.md` \u00a70.5 \u7b2c 1 \u6761\u3002
__aicore__ inline void RadiusCsrIntMulScalar(const LocalTensor<int32_t> &dst,
                                             const LocalTensor<int32_t> &src,
                                             int32_t c, int32_t len,
                                             const LocalTensor<int32_t> &wk) {
    //   dst = src * c\uff08`c >= 1`\uff09\uff0c\u4e8c\u8fdb\u5236**\u9ad8\u4f4d\u4f18\u5148**\u9636\u68af\uff1a
    //   1 \u6b21\u62f7\u8d1d + floor(log2 c) \u6b21\u52a0\u500d + (popcount(c)-1) \u6b21\u52a0\u6cd5\u3002
    //   \u52a0\u500d\u5199\u6210 `Add(wk, cur, cur)`\uff08dst != \u4e24\u4e2a src\uff0c\u5148\u4f8b L3779 `Add(t2, r, r, nb)`\uff09\uff0c
    //   `cur/alt` \u6bcf\u8f6e\u4e92\u6362 \u21d2 \u6c38\u8fdc\u4e0d\u51fa\u73b0 `Add(x,x,x)` \u8fd9\u79cd\u4e09\u91cd\u522b\u540d\uff1b
    //   \u672b\u8f6e\u7528 `last` \u5947\u5076\u5224\u7ed3\u679c\u843d\u5728\u54ea\u5e73\u9762\uff08\u7eaf\u6807\u91cf\u5206\u652f\uff0c\u6bcf\u5757\u4e00\u6b21\u3001\u4e0d\u5728\u9010\u70b9\u5faa\u73af\u91cc\uff09\u3002
    const uint32_t n = (uint32_t)len;
    Adds(dst, src, (int32_t)0, n);                             PipeBarrier<PIPE_V>();
    int32_t last = 0;
    while ((c >> (last + 1)) != 0) { ++last; }
    LocalTensor<int32_t> cur = dst;
    LocalTensor<int32_t> alt = wk;
    for (int32_t b = last - 1; b >= 0; --b) {
        Add(alt, cur, cur, n);                                 PipeBarrier<PIPE_V>();
        LocalTensor<int32_t> nxt = alt;
        alt = cur;
        cur = nxt;
        if (((c >> b) & 1) != 0) {
            Add(cur, cur, src, n);                             PipeBarrier<PIPE_V>();
        }
    }
    if ((last & 1) != 0) { Adds(dst, cur, (int32_t)0, n);      PipeBarrier<PIPE_V>(); }
}

template <int DD>
__aicore__ inline void RadiusCsrCidInt(const RadiusCsrUB<DD> &u,
                                       const LocalTensor<float> &src,
                                       const LocalTensor<uint32_t> &idxt,
                                       const float *mn, const float *iv, const int32_t *gn,
                                       int32_t len, int32_t gx, int32_t gy) {
    LocalTensor<float> px = u.tmp;
    LocalTensor<float> py = u.hits.template ReinterpretCast<float>();
    LocalTensor<float> pz = u.ppz;      // `DD==2` \u4e0d\u8bfb\u4e0d\u5199\uff08\u4e14\u4e0e cidA..cidE \u540c\u5730\u5740\uff09\uff1b`DD==3` \u662f\u771f\u5e73\u9762
    RadiusCsrCidPlanesF((int32_t)DD, src, idxt, mn, iv, gn, len, px, py, pz);
    const uint32_t n = (uint32_t)len;
    LocalTensor<int32_t> a = u.cidA;
    LocalTensor<int32_t> b = u.cidB;
    LocalTensor<int32_t> c = u.cidC;
    LocalTensor<int32_t> d = u.cidD;
    Cast(a, px, RoundMode::CAST_FLOOR, len);                   PipeBarrier<PIPE_V>();   // a = cx
    Cast(b, py, RoundMode::CAST_FLOOR, len);                   PipeBarrier<PIPE_V>();   // b = cy
    if constexpr (DD == 3) {
        LocalTensor<int32_t> e = u.cidE;
        Cast(c, pz, RoundMode::CAST_FLOOR, len);               PipeBarrier<PIPE_V>();   // c = cz
        RadiusCsrIntMulScalar(d, c, gy, len, e);                                          // d = cz*gy
        Add(b, b, d, n);                                       PipeBarrier<PIPE_V>();   // b = cy + cz*gy
        RadiusCsrIntMulScalar(c, b, gx, len, d);                                          // c = (cy+cz*gy)*gx
        Add(a, a, c, n);                                       PipeBarrier<PIPE_V>();   // a = cid
    } else {
        RadiusCsrIntMulScalar(c, b, gx, len, d);                                          // c = cy*gx
        Add(a, a, c, n);                                       PipeBarrier<PIPE_V>();   // a = cid
    }
}

"""
rep('helper', """template <int DD>
__aicore__ inline void RadiusCsrPrefixVec(RadiusCsrUB<DD> &u, const LocalTensor<float> &src,
""", HELPER + """template <int DD>
__aicore__ inline void RadiusCsrPrefixVec(RadiusCsrUB<DD> &u, const LocalTensor<float> &src,
""")

# ---------------------------------------------------------------- 5) 平面句柄本地别名退役
rep('drop-planes', """    LocalTensor<float> cidPX = u.tmp;
    LocalTensor<float> cidPY = u.hits.template ReinterpretCast<float>();
    LocalTensor<float> cidPZ = u.ppz;
""", """    // [v2174] \u4e09\u5f20 float \u5e73\u9762\u7684\u672c\u5730\u53e5\u67c4\u5df2\u9000\u5f79\uff1a\u73b0\u5728\u7531 `RadiusCsrCidInt` \u5185\u90e8\u81ea\u5df1\u53d6
    //   `u.tmp / u.hits(float \u89c6\u56fe) / u.ppz`\uff0c\u5e76\u76f4\u63a5\u4ea7\u51fa int32 \u683c\u53f7\u5e73\u9762 `u.cidA`\u3002
""")

# ---------------------------------------------------------------- 6) 旧注释勘误（CAST_FLOOR 不是禁项）
rep('comment-fix', """    //   \u26a0\ufe0f \u672c\u8f6e\u5f03\u7528\u300c\u4e09\u5e73\u9762\u5408\u6210\u5355\u5e73\u9762\u300d\uff1a\u5e73\u9762\u91cc\u5b58\u7684\u662f **\u672a\u622a\u65ad** \u7684 `(v-mn)*iv`\uff0c\u7236\u5305\u5148\u9010\u5e73\u9762 `(int32)` \u518d\u6574\u6570\u52a0\u6743\uff0c
    //      \u5408\u6210\u540e\u4e00\u6b21\u622a\u65ad**\u4e0d\u7b49\u4ef7**\uff08c3 \u4e94\u4f8b A/B \u9010\u5b57\u8282\u4e0d\u540c\uff0c40 \u7ebf\u7a0b\u56de\u5f52\u5f53\u573a\u6293\u5230\uff09\u21d2 \u8be5\u673a\u5236\u9700\u8981 float\u2192int32 \u5411\u91cf\u622a\u65ad\uff0c
    //      \u800c `CAST_FLOOR` \u662f\u7981\u9879\u3001`CAST_NONE`(float\u2192int) \u7684\u53d6\u6574\u8bed\u4e49\u672c\u4ed3\u65e0\u771f\u673a\u8bc1\u636e \u21d2 \u4e0d\u505a\u3002
""", """    //   \u26a0\ufe0f v2118 \u5f53\u65f6\u5f03\u7528\u300c\u4e09\u5e73\u9762\u5408\u6210\u5355\u5e73\u9762\u300d\u7684**\u7406\u7531\u53ea\u5bf9\u4e00\u534a**\uff1a\u5e73\u9762\u91cc\u5b58\u7684\u662f **\u672a\u622a\u65ad** \u7684 `(v-mn)*iv`\uff0c
    //   \u5148\u5408\u6210\u518d\u4e00\u6b21\u622a\u65ad\u786e\u5b9e**\u4e0d\u7b49\u4ef7**\uff08c3 \u4e94\u4f8b A/B \u9010\u5b57\u8282\u4e0d\u540c\uff09\uff1b\u4f46\u300c`CAST_FLOOR` \u662f\u7981\u9879\u300d**\u4e0d\u6210\u7acb**\uff1a
    //   `refs/others/code/op_kernel/pinv_dsl_window.h` L1498/L1585 \u662f\u540c\u5e73\u53f0\u771f\u5b9e\u63d0\u4ea4\u91cc\u7684
    //   `Cast(int32, float, RoundMode::CAST_FLOOR, n)`\uff0c\u5b98\u65b9 A2 \u652f\u6301\u8868\u4e5f\u5217\u4e86 FLOOR\u3002\u21d2 [v2174] \u6539\u6210\u300c\u9010\u5e73\u9762\u5411\u91cf\u622a\u65ad
    //   + \u6574\u6570\u9636\u68af\u52a0\u6743\u300d\uff08\u4e0d\u5408\u6210\uff0c\u4fdd\u6301\u6bcf\u4e2a\u5e73\u9762\u5404\u81ea\u622a\u65ad\uff09\uff0c\u89c1 `RadiusCsrCidInt`\u3002
""")

# ---------------------------------------------------------------- 7) 阶段 2 点侧
rep('s2pts', """        RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
        PipeBarrier<PIPE_ALL>();                    // V \u5199\u4e09\u5e73\u9762 -> S \u8bfb\uff08\u4e0b\u9762\u9010\u70b9\u6807\u91cf\u7d2f\u8ba1\uff09
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = (int32_t)cidPX.GetValue((uint32_t)t)
                              + (int32_t)cidPY.GetValue((uint32_t)t) * gx
                              + ((DD == 3) ? (int32_t)cidPZ.GetValue((uint32_t)t) * gxy : 0);
""", """        // [v2174] \u683c\u53f7\u6574\u6761\u7b97\u8fdb\u5411\u91cf\u57df \u21d2 \u4e0b\u9762\u6bcf\u70b9\u53ea\u5269 1 \u6b21 UB \u6807\u91cf\u8bfb\uff08\u65e7\uff1a3 \u8bfb + 2 \u4e58 + 3 \u622a\u65ad\uff09
        RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
        PipeBarrier<PIPE_ALL>();                    // V \u5199 int32 \u683c\u53f7\u5e73\u9762 -> S \u8bfb\uff08\u4e0b\u9762\u9010\u70b9\u6807\u91cf\u7d2f\u8ba1\uff09
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
""")

# ---------------------------------------------------------------- 8) 阶段 2 查询侧（原 `c4f` 门取消）
rep('s2qry', """        if (c4f) {
            // [v2113 \u673a\u5236 A] \u67e5\u8be2\u683c\u53f7\u6539\u8d70\u4e0e\u70b9\u4fa7\u540c\u4e00\u6761\u5411\u91cf\u7b97\u5f0f\uff08\u6bcf\u67e5\u8be2\u7701 ~7 \u6761\u6807\u91cf\u6d6e\u70b9\u8fd0\u7b97\uff1b\u622a\u65ad/\u5939\u7d27\u7ed3\u679c\u9010\u70b9\u7b49\u4ef7\uff09
            PipeBarrier<PIPE_V>();                 // DMA/Cast \u5199 raw -> V Gather \u8bfb
            RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
            PipeBarrier<PIPE_ALL>();               // V \u5199\u5e73\u9762 -> S \u8bfb
        }
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            int32_t cid;
            if (c4f) {
                cid = (int32_t)cidPX.GetValue((uint32_t)t) + (int32_t)cidPY.GetValue((uint32_t)t) * gx;
            } else {
                const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
                const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
                const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
                cid = RadiusCsrCid(gmn, iv, gn, DD, vx, vy, vz);
            }
""", """        // [v2174] \u67e5\u8be2\u4fa7\u4e0e\u70b9\u4fa7\u540c\u4e00\u6761\u5411\u91cf\u6574\u6570\u7b97\u5f0f\uff1a\u53d6\u6d88\u7236\u5305\u7684 `if (c4f)` \u95e8
        //   \uff08\u65e7\u975e-c4f \u5206\u652f\u662f**\u9010\u67e5\u8be2\u7eaf\u6807\u91cf** `RadiusCsrCid`\uff0c`D=3` \u6863\u4e0a\u5b83\u4e00\u76f4\u5728\u8dd1\uff09\u3002
        PipeBarrier<PIPE_V>();                     // DMA/Cast \u5199 raw -> V Gather \u8bfb
        RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
        PipeBarrier<PIPE_ALL>();                   // V \u5199 int32 \u683c\u53f7\u5e73\u9762 -> S \u8bfb
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const int32_t cid = u.cidA.GetValue((uint32_t)t);
""")

# ---------------------------------------------------------------- 9) 阶段 4 点侧
rep('s4pts', """        if (!cidCache) {                            // fail-open\uff1a\u683c\u53f7\u88c5\u4e0d\u4e0b \u21d2 \u4e0e\u9636\u6bb5 2 \u540c\u4e00\u6761\u5411\u91cf\u7b97\u5f0f\u91cd\u7b97
            PipeBarrier<PIPE_V>();
            RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + pb0 + t))
                : ((int32_t)cidPX.GetValue((uint32_t)t) + (int32_t)cidPY.GetValue((uint32_t)t) * gx
                   + ((DD == 3) ? (int32_t)cidPZ.GetValue((uint32_t)t) * gxy : 0));
""", """        if (!cidCache) {                            // fail-open\uff1a\u683c\u53f7\u88c5\u4e0d\u4e0b \u21d2 \u4e0e\u9636\u6bb5 2 \u540c\u4e00\u6761\u5411\u91cf\u7b97\u5f0f\u91cd\u7b97
            PipeBarrier<PIPE_V>();
            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t pb0 = (int32_t)(st - p0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + pb0 + t))
                : u.cidA.GetValue((uint32_t)t);
""")

# ---------------------------------------------------------------- 10) 阶段 4 查询侧
rep('s4qry', """        if (!cidCache) {                            // \u540c\u4e0a\uff1a\u67e5\u8be2\u4fa7 fail-open
            PipeBarrier<PIPE_V>();
            RadiusCsrCidPlanesF(DD, u.raw, cidTab, gmn, iv, gn, len, cidPX, cidPY, cidPZ);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t))
                : ((int32_t)cidPX.GetValue((uint32_t)t) + (int32_t)cidPY.GetValue((uint32_t)t) * gx
                   + ((DD == 3) ? (int32_t)cidPZ.GetValue((uint32_t)t) * gxy : 0));
""", """        if (!cidCache) {                            // \u540c\u4e0a\uff1a\u67e5\u8be2\u4fa7 fail-open
            PipeBarrier<PIPE_V>();
            RadiusCsrCidInt<DD>(u, u.raw, cidTab, gmn, iv, gn, len, gx, gy);
            PipeBarrier<PIPE_ALL>();
        }
        const int32_t qb0 = (int32_t)(st - q0);
        for (int32_t t = 0; t < len; ++t) {
            const float vx = u.raw.GetValue((uint32_t)(t * DD + 0));
            const float vy = u.raw.GetValue((uint32_t)(t * DD + 1));
            const float vz = (DD == 3) ? u.raw.GetValue((uint32_t)(t * DD + 2)) : 0.0f;
            const int32_t cid = cidCache
                ? cidP.GetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t))
                : u.cidA.GetValue((uint32_t)t);
""")

assert 'cidPX' not in src and 'cidPY' not in src and 'cidPZ' not in src, 'stale plane handle left'
assert '\r\n' not in src and '\r' not in src
out = io.open(P, 'w', encoding='utf-8', newline='\n')
out.write(src)
out.close()
print('PATCH OK  bytes %d -> %d  (+%d)  hits=%s' % (orig_len, len(src), len(src) - orig_len, ','.join(hits)))
