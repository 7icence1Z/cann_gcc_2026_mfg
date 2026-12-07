# -*- coding: utf-8 -*-
"""v2041-csr-v3 生成器：从 `ops/radius/v2038-csr-v2` 派生（= v2032b + P0/P0b/P1/P3）。

只做一件事：把**锚点唯一**的若干处结构改动写进 `op_kernel/radius.cpp`。
每个锚点断言命中恰好 1 次；任何一次不中 ⇒ 立即退出，绝不半改。

用法：`python -X utf8 build/v2041_csr_v3/gen.py`
"""
import hashlib
import os

ROOT = r"D:\cann_gcc_2026_mfg"
PARENT = os.path.join(ROOT, "ops", "radius", "v2038-csr-v2")
OUT = os.path.join(ROOT, "ops", "radius", "v2041-csr-v3")
KNAME = os.path.join("op_kernel", "radius.cpp")

src = open(os.path.join(PARENT, KNAME), encoding="utf-8", newline="").read()
if "\r\n" in src:
    raise SystemExit("父包内核含 CRLF，拒改")
orig_len = len(src)
LOG = []


def rep(text, old, new, tag):
    n = text.count(old)
    if n != 1:
        raise SystemExit("[%s] 锚点命中 %d 次（要求 1）" % (tag, n))
    LOG.append((tag, len(old.encode("utf-8")), len(new.encode("utf-8"))))
    return text.replace(old, new)


def splice(text, start_mark, end_mark, new, tag):
    """把 [start_mark, end_mark) 整段换成 new（end_mark 本身保留）。"""
    if text.count(start_mark) != 1 or text.count(end_mark) != 1:
        raise SystemExit("[%s] 切片标记命中 %d / %d 次（要求 1/1）"
                         % (tag, text.count(start_mark), text.count(end_mark)))
    i = text.index(start_mark)
    j = text.index(end_mark)
    if j <= i:
        raise SystemExit("[%s] 切片标记顺序反了" % tag)
    LOG.append((tag, len(text[i:j].encode("utf-8")), len(new.encode("utf-8"))))
    return text[:i] + new + text[j:]


# ======================= A0. UB 布局：排序工作区 512 → 2048 对 =======================
src = rep(
    src,
    "    LocalTensor<float>    spA  {TPosition::VECCALC, 180736, 512};\n"
    "    LocalTensor<float>    spB  {TPosition::VECCALC, 182784, 512};",
    "    LocalTensor<float>    spA  {TPosition::VECCALC, 180736, 2048};   // [v2041] 1024 对 x 8 B\n"
    "    //   [v2041] `spB` 迁到阶段 3/4 之后即**永久失效**的 `cAcc`+`qAcc` 段（`[30720,38912)`，\n"
    "    //   原 `cAcc[0,1280)` + `qAcc[0,768)`；阶段 5 起这两个表再不被读）。\n"
    "    //   => 1024 lane 排序的两块 8 KiB 缓冲全落在既有 UB 内，峰值仍是 180736+8192 = 188928 <= 192512。\n"
    "    LocalTensor<float>    spB  {TPosition::VECCALC, 30720, 2048};",
    "A0-struct",
)

src = rep(
    src,
    'static_assert(182784 + 512 * 4 <= 192512, "v2032 sort-pool workspace fits the free UB tail");',
    'static_assert(180736 + 2048 * 4 <= 192512, "v2041 sort workspace spA fits the free UB tail");\n'
    'static_assert(30720 + 2048 * 4 <= 40960, "v2041 sort workspace spB aliases dead cAcc/qAcc");',
    "A0-assert",
)

# ======================= A1. 排序小表铺到 1024 lane =======================
src = rep(src,
          "    for (int32_t sp = 8; sp < 256; sp = sp << 1) {",
          "    for (int32_t sp = 8; sp < 1024; sp = sp << 1) {          // [v2041] 256 -> 1024",
          "A1-ramp")
src = rep(src,
          "    for (int32_t sp = 0; sp < 256; sp += 64) {",
          "    for (int32_t sp = 0; sp < 1024; sp += 64) {             // [v2041] 256 -> 1024",
          "A1-off8")

# ======================= A2. 通用归并树 + 任意长度排池 =======================
NEW_SORT = r"""// ========== [v2041] 任意 64 对齐长度（<= 1024 lane）的通用池排序 ==========
//   `Sort32`(repeat = n/32，每块 32 lane 降序) -> 4 路 `MrgSort` 归并树（每级 4 合 1）。
//   每条 run 的**长度逐个记在标量数组里**（4 合 1 之后余数组长度各不相同，不能假设定长）。
//   余数 1 条（`nrun % 4 == 1`）不调 `MrgSort`（`validBit = 1` 不合法，官方只给 3/7/15），
//   改用 `Adds(..., 0.0f)` 整段搬运；payload 是 <= 1030 的整数位型（次正规数）=> +0.0f 逐位精确。
//   红线：`MrgSort` 的 dst 与**所有有效 src** 不重叠 => `spA` / `spB` 两块轮换；src 8 B、dst 32 B 对齐。
//   返回**结果所在的那块 tensor**（级数为奇数时落在 `spB`）=> 省掉一次整段拷贝。
__aicore__ inline LocalTensor<float> RadiusSortGP(RadiusCsrUB &u, const LocalTensor<float> &sf,
                                                  const LocalTensor<uint32_t> &idx, uint32_t n) {
    const uint32_t nb = n / 32u;                       // 32-lane 块数, 属于 [2, 32]
    Sort32(u.spA, sf, idx, (int32_t)nb);
    PipeBarrier<PIPE_V>();
    int32_t rl[32];
    for (uint32_t i = 0; i < nb; ++i) { rl[i] = 32; }
    uint32_t nrun = nb, inA = 1u, snum[4];
    while (nrun > 1u) {
        LocalTensor<float> &srcT = inA ? u.spA : u.spB;
        LocalTensor<float> &dstT = inA ? u.spB : u.spA;
        int32_t nl2[32];
        uint32_t r = 0u, o = 0u, g = 0u, srcOff = 0u;
        while (r < nrun) {
            uint32_t take = nrun - r;
            if (take > 4u) { take = 4u; }
            if (take == 1u) {                          // 孤 run：整段搬运（不调 MrgSort）
                const uint32_t len = (uint32_t)rl[r];
                //   用 **int32 域的 Adds** 搬运（`+0`），不走浮点：910B 若开 FTZ/DAZ，
                //   payload 的次正规位型（lanes 1..1030）会被刷成 0 => 索引表全乱。
                Adds(dstT.ReinterpretCast<int32_t>()[o * 2u],
                     srcT.ReinterpretCast<int32_t>()[srcOff * 2u], (int32_t)0, len * 2u);
                nl2[g++] = rl[r];
                o += len; srcOff += len; r += 1u;
                continue;
            }
            uint32_t offs[4];
            uint16_t cl[4];
            uint32_t acc = srcOff;
            for (uint32_t k = 0u; k < take; ++k) {
                offs[k] = acc;
                cl[k]   = (uint16_t)rl[r + k];
                acc += (uint32_t)rl[r + k];
            }
            for (uint32_t k = take; k < 4u; ++k) { offs[k] = offs[0]; cl[k] = cl[0]; }
            const uint16_t vbit = (uint16_t)((1u << take) - 1u);
            MrgSortSrcList<float> sl(srcT[offs[0] * 2u], srcT[offs[1] * 2u],
                                     srcT[offs[2] * 2u], srcT[offs[3] * 2u]);
            MrgSort<float, false>(dstT[o * 2u], sl, cl, snum, vbit, 1);
            nl2[g++] = (int32_t)(acc - srcOff);
            o += acc - srcOff;
            srcOff = acc;
            r += take;
        }
        PipeBarrier<PIPE_V>();
        for (uint32_t i = 0; i < g; ++i) { rl[i] = nl2[i]; }
        nrun = g;
        inA ^= 1u;
    }
    return inA ? u.spA : u.spB;
}

// 排池（任意长度）：把池 `[0,n)` 按 j 升序**原地**重排（x / y [/ z] / j 四个平面同一置换）。
//   `pbase` = payload 在 8 B 排序对里的字节偏移（由 `RadiusSortCalib` 标定）。
template <int DD>
__aicore__ inline void RadiusSortPoolG(RadiusCsrUB &u, uint32_t pbase, uint32_t n,
                                       const LocalTensor<int32_t> &sramp,
                                       const LocalTensor<int32_t> &off8) {
    //   sf = -j - 1e30*(j<0)：`-j` => "降序"等价于 "j 升序"；`j == -1` 的填充槽被罚到池尾
    Muls(u.dd, u.ppj, -1.0f, n);
    Maxs(u.tmp, u.dd, 0.0f, n);
    Mins(u.tmp, u.tmp, 1.0f, n);
    Muls(u.tmp, u.tmp, 1.0e30f, n);
    Sub(u.dd, u.dd, u.tmp, n);
    PipeBarrier<PIPE_V>();
    LocalTensor<float> res = RadiusSortGP(u, u.dd, sramp.ReinterpretCast<uint32_t>(), n);
    //   取 payload（排后 lane 号）-> 字节偏移 8i -> x / y [/ z] / j 各 `Gather` 一次
    Gather(u.hits, res.ReinterpretCast<int32_t>(), off8.ReinterpretCast<uint32_t>(), pbase, n);
    PipeBarrier<PIPE_V>();
    Add(u.qTot, u.hits, u.hits, n);
    Add(u.qTot, u.qTot, u.qTot, n);
    PipeBarrier<PIPE_V>();
    Gather(u.dd,   u.ppx, u.qTot.ReinterpretCast<uint32_t>(), 0u, n);
    Gather(u.tmp,  u.ppy, u.qTot.ReinterpretCast<uint32_t>(), 0u, n);
    Gather(u.qAcc, u.ppj, u.qTot.ReinterpretCast<uint32_t>(), 0u, n);
    if (DD == 3) { Gather(u.raw, u.ppz, u.qTot.ReinterpretCast<uint32_t>(), 0u, n); }
    PipeBarrier<PIPE_V>();
    Adds(u.ppx, u.dd,   0.0f, n);
    Adds(u.ppy, u.tmp,  0.0f, n);
    Adds(u.ppj, u.qAcc, 0.0f, n);
    if (DD == 3) { Adds(u.ppz, u.raw, 0.0f, n); }
    PipeBarrier<PIPE_ALL>();
}

"""
src = splice(src, "// 排池：把池", "// 排池硬件自检", NEW_SORT, "A2-sortpool")

# ======================= A3. 自检：256 定长 + 通用 96/1024 =======================
NEW_CALIB = r"""// 排池硬件自检（fail-closed）：返回**可信的最大排序长度**（0 / 256 / 1024）。
//   第一段：血统的 256-lane 定长路径（`RadiusSort256`），逐槽核对 payload 序列 262,261,...,7 => 标定 `pbase`。
//   第二段 [v2041]：生产用的**通用归并树**在 nb=3（余数 3 路收尾）与 nb=32（三级归并）上各跑一遍。
//   任一段不符 => 降级（256 / 0），绝不放行未验证的结构。
__aicore__ inline int32_t RadiusSortCalib(RadiusCsrUB &u, uint32_t &pbase,
                                          const LocalTensor<int32_t> &sramp,
                                          const LocalTensor<int32_t> &off8) {
    Cast(u.dd, sramp, RoundMode::CAST_NONE, 256u);       // score = +i
    Adds(u.qTot, sramp, (int32_t)7, 256u);               // payload = i + 7
    PipeBarrier<PIPE_V>();
    RadiusSort256(u, u.dd, u.qTot.ReinterpretCast<uint32_t>());
    SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
    const LocalTensor<int32_t> pi = u.spA.ReinterpretCast<int32_t>();
    if (u.spA.GetValue(0u) == 255.0f && pi.GetValue(1u) == 262) { pbase = 4u; }
    else if (pi.GetValue(0u) == 262 && u.spA.GetValue(1u) == 255.0f) { pbase = 0u; }
    else { return 0; }
    const uint32_t lo = (pbase == 4u) ? 1u : 0u;
    for (int32_t s = 0; s < 256; ++s) {
        if (pi.GetValue((uint32_t)(2 * s) + lo) != 262 - s) { return 0; }
    }
    for (int32_t pass = 0; pass < 2; ++pass) {
        const uint32_t nn = (pass == 0) ? 96u : 1024u;
        Cast(u.dd, sramp, RoundMode::CAST_NONE, nn);
        Adds(u.qTot, sramp, (int32_t)7, nn);
        PipeBarrier<PIPE_V>();
        LocalTensor<float> res = RadiusSortGP(u, u.dd, u.qTot.ReinterpretCast<uint32_t>(), nn);
        SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);
        const LocalTensor<int32_t> ri = res.ReinterpretCast<int32_t>();
        const uint32_t stp = (nn > 256u) ? 32u : 1u;
        const uint32_t slo = 1u - lo;                      // 8 B 对里 score 所在的 4 B 槽
        for (uint32_t s = 0; s < nn; s += stp) {
            if (res.GetValue(2u * s + slo) != (float)(int32_t)(nn - 1u - s)) { return 256; }
            if (ri.GetValue(2u * s + lo) != (int32_t)(nn + 6u - s)) { return 256; }
        }
    }
    return 1024;
}

template <int DD, bool FP16>
"""
src = splice(src, "// 排池硬件自检", "__aicore__ inline void RadiusCsrLoadPts", NEW_CALIB, "A3-calib")
if "RadiusSortCalib(RadiusCsrUB &u, uint32_t &pbase) {" in src:
    raise SystemExit("A3 残留旧自检")

# ======================= A4. 阶段 5 门放宽 =======================
src = rep(src,
          "    bool     spCal = false;\n",
          "    bool     spCal = false;\n"
          "    int32_t  spNmax = 0;      // [v2041] 自检通过的最大排序长度（0 / 256 / 1024）\n",
          "A4-decl")
src = rep(src,
          "            bool spOK = (DD == 2) && (qn >= 4) && (real >= 64) && (used <= 256);",
          "            //   [v2041] 门放宽：1) 长度上限从写死的 256 换成**自检通过的通用长度** `spNmax`（<= 1024）；\n"
          "            //   2) `qn >= 4` -> `qn >= 2`（排序价按格摊，2 条查询即回本）；\n"
          "            //   3) 去掉 `(DD == 2)`：`ppz` 现在与 x/y/j 同置换，DD=3 走同一条排池路。\n"
          "            bool spOK = (qn >= 2) && (real >= 64) && (al64 <= 1024);",
          "A4-gate")
src = rep(src,
          "                    spCal = RadiusSortCalib(u, spPbase, u.cMy);",
          "                    spNmax = RadiusSortCalib(u, spPbase, u.cMy, u.qMy);\n"
          "                    spCal = (spNmax > 0);",
          "A4-calib-call")
src = rep(src,
          "                spOK = spCal;\n",
          "                spOK = spCal && (al64 <= spNmax);\n",
          "A4-calib-gate")
src = rep(src,
          "            const uint32_t al = (uint32_t)(spOK ? 256 : al64);",
          "            const uint32_t al = (uint32_t)al64;   // [v2041] 排池长度 = 池长（不再写死 256）",
          "A4-al")
src = rep(src,
          "            if (spOK) { RadiusSortPool(u, spPbase, u.cMy, u.qMy); }   // [v2032] 整池按 j 升序一次排好",
          "            if (spOK) { RadiusSortPoolG<DD>(u, spPbase, al, u.cMy, u.qMy); }   // [v2041] 任意长度整池排好",
          "A4-call")

# ======================= A5. 阶段 5 距离链查询批（Tb = min(4, 4096/ceil256(al))）=======================
A5_HEAD = r"""                // ===== [v2041] 查询维批处理：`Tb` 条查询铺进同一轮宽 op（对齐 `RadiusCellExactFast`）=====
                //   每维 `Tb` 条 `Adds`（各自只写本片 `al` lane，落点 `t*as`）+ 1 条 `Mul`(`w` lane)；
                //   `as = ceil256(al)` ⇒ 每片起始 bit 是 256 的倍数 ⇒ 掩码字节偏移 `t*as/8` 是 32 B 倍数
                //   （`GatherMask` 掩码基址硬要求）=> **一条 `CompareScalar` 算完整批**。
                //   `[al, as)` 的间隙 lane 是残值：`w = nb*as` 让 `Mul/Mins/Add` 顺手算它们，
                //   而 `GatherMask` 只读每片前 `al` 个 bit ⇒ 间隙里的 inf/nan 无害。
                //   逐位等价：`d2 = (x-qx)^2 + (y-qy)^2 [+ (z-qz)^2]` 每条 lane 与逐查询串行**同一 IEEE 运算**，
                //   批量只改"落点 / lane 数"，不改任何一条 lane 的算式；`nb == 1` 时与老路逐位同。
                //   `dB = u.dd` / `tB = u.tmp`：排池那段结束后两者都已死，**零新增 UB**。
                //   价（`p = max(73, 0.036*lanes)`）：每查询从 `2*DD+1` 条 `al`-lane op（c4 `al<=512` 全是 73）
                //   降到 `(DD*Tb + 2*DD - 1)/Tb` 条 ⇒ c4 的 365 cycle/查询 -> ~200。
                const int32_t as = (int32_t)((al + 255u) & ~255u);
                int32_t TbB = 4096 / (as > 0 ? as : 256);
                if (TbB > 4) { TbB = 4; }
                if (TbB < 1) { TbB = 1; }
                LocalTensor<float> dB = u.dd;
                LocalTensor<float> tB = u.tmp;
                int32_t q = 0;
                while (q < qm) {
                    const int32_t nb = ((qm - q) >= TbB) ? TbB : 1;
                    const int32_t w = nb * as;
                    for (int32_t d = 0; d < DD; ++d) {
                        auto src = (d == 0) ? u.ppx : ((d == 1) ? u.ppy : u.ppz);
                        auto tgt = (d == 0) ? dB : tB;
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const float y = u.qcb.GetValue((uint32_t)(d * RadiusCsrUB::qblk + q + ts));
                            Adds(tgt[ts * as], src, -y, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tgt, tgt, tgt, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        if (d) { Add(dB, dB, tgt, (uint32_t)w); PipeBarrier<PIPE_V>(); }
                    }
                    if (spOK && a.ignSame) {
                        for (int32_t ts = 0; ts < nb; ++ts) {
                            const int32_t qi2 = (int32_t)u.qif.GetValue((uint32_t)(q + ts));
                            Adds(tB[ts * as], u.ppj, -(float)(int32_t)qi2, al);
                        }
                        PipeBarrier<PIPE_V>();
                        Mul(tB, tB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Mins(tB, tB, 1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Adds(tB, tB, -1.0f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Muls(tB, tB, -1.0e30f, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                        Add(dB, dB, tB, (uint32_t)w);
                        PipeBarrier<PIPE_V>();
                    }
                    CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
                    PipeBarrier<PIPE_V>();
                    for (int32_t tq = 0; tq < nb; ++tq) {
                        const int32_t qq = q + tq;
                        const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)qq);
                        const int64_t slot = qi * kk;
"""
src = splice(src, "                for (int32_t q = 0; q < qm; ++q) {\n"
                  "                    const float qx = u.qcb.GetValue((uint32_t)q);\n"
                  "                    const float qy = u.qcb.GetValue((uint32_t)(RadiusCsrUB::qblk + q));\n"
                  "                    const float qz = (DD == 3) ? u.qcb.GetValue((uint32_t)(2 * RadiusCsrUB::qblk + q)) : 0.0f;\n"
                  "                    const int64_t qi = (int64_t)(int32_t)u.qif.GetValue((uint32_t)q);\n"
                  "                    const int64_t slot = qi * kk;\n"
                  "                    Adds(u.dd, u.ppx, -qx, al);",
             "                    uint64_t nh = 0;", A5_HEAD, "A5-head")
src = rep(src,
          "                               u.msk.ReinterpretCast<uint32_t>(), true, al, {1, 1, 0, 0}, nh);",
          "                               u.msk.ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],\n"
          "                               true, al, {1, 1, 0, 0}, nh);",
          "A5-mask")
TAIL_OLD = ("                    //   `row64` \u662f `u.hits` \u7684 int64 \u89c6\u56fe \u21d2 MTE3 \u8bfb\u5b8c\u540e\u4e0b\u4e00\u67e5\u8be2\u7684 `GatherMask` \u624d\u80fd\u8986\u5199 `hits`\uff08WAR\uff09\u3002\n"
            "                    SetFlag<HardEvent::MTE3_V>(0);\n"
            "                    WaitFlag<HardEvent::MTE3_V>(0);\n"
            "                }\n"
            "                PipeBarrier<PIPE_ALL>();")
TAIL_NEW = ("                    //   `row64` \u662f `u.hits` \u7684 int64 \u89c6\u56fe \u21d2 MTE3 \u8bfb\u5b8c\u540e\u4e0b\u4e00\u67e5\u8be2\u7684 `GatherMask` \u624d\u80fd\u8986\u5199 `hits`\uff08WAR\uff09\u3002\n"
            "                    SetFlag<HardEvent::MTE3_V>(0);\n"
            "                    WaitFlag<HardEvent::MTE3_V>(0);\n"
            "                    }   // tq\n"
            "                    q += nb;\n"
            "                }       // while (q < qm)\n"
            "                PipeBarrier<PIPE_ALL>();")
src = rep(src, TAIL_OLD, TAIL_NEW, "A5-tail")

out = os.path.join(OUT, KNAME)
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)

print("v2041-csr-v3 kernel: %d -> %d B (%+d)" % (orig_len, len(src), len(src) - orig_len))
for tag, a, b in LOG:
    print("  %-14s -%d/+%d B" % (tag, a, b))
if "\r\n" in src:
    raise SystemExit("输出含 CRLF")
tot = 0
for rel in ("op_kernel/radius.cpp", "op_host/radius.cpp",
            "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
    p = os.path.join(OUT, rel)
    b = open(p, "rb").read()
    tot += len(b)
    print("  %-34s %7d B  md5 %s" % (rel, len(b), hashlib.md5(b).hexdigest()))
print("  4-file total = %d B (limit 399360)  %s" % (tot, "OK" if tot < 399360 else "FAIL"))
