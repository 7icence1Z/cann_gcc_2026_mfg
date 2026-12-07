# -*- coding: utf-8 -*-
"""v2140-csr-stage4: Stage 4 标量散列 8 B 对打包（唯一变量）。

用法: python -X utf8 build/v2140_patch.py
就地改写 ops/radius/v2140-csr-stage4/op_kernel/radius.cpp（LF 写出，断言每处替换恰好命中一次）。
"""
import sys
from pathlib import Path

P = Path("ops/radius/v2140-csr-stage4/op_kernel/radius.cpp")
src = P.read_text(encoding="utf-8", newline="")
assert "\r" not in src, "source already has CR"

REPL = []   # (old, new, tag)


# ---------------------------------------------------------------- E1 打包原语
REPL.append((
"""__aicore__ inline HT RadiusHalfFromFloat(float f) {
    return RadiusHalfFromBits<HT>(RadiusF32ToF16Bits(f));
}
""",
"""__aicore__ inline HT RadiusHalfFromFloat(float f) {
    return RadiusHalfFromBits<HT>(RadiusF32ToF16Bits(f));
}

// ===== [v2140] 8 B 对打包：把两个 fp32 的**位型**装进一个 int64，供一次标量 GM 存落地 =====
//   小端：低 32 位 = `lo`（记录的第 0 个 float）、高 32 位 = `hi`（第 1 个）。
//   反向解交错不需要新表：`cidTabI`（`RadiusCsrGatherTab` 造的 `8i` 字节坡道）正是
//   `Gather(.., byteOffset 0/4, ..)` 需要的下标；阶段 4 之后该表已死，可直接复用。
__aicore__ inline int64_t RadiusPack2F(float lo, float hi) {
    union { float f; uint32_t u; } a, b;
    a.f = lo;
    b.f = hi;
    const uint64_t l = (uint64_t)a.u;
    const uint64_t h = (uint64_t)b.u;
    return (int64_t)(l | (h << 32));
}
""",
"E1"))


# ------------------------------------------------- E2 开关 + 4 个 int64 面指针
REPL.append((
"""    __gm__ float *pCN = reinterpret_cast<__gm__ float *>((cnInO1 ? b1 : b0) + cnOff);
""",
"""    __gm__ float *pCN = reinterpret_cast<__gm__ float *>((cnInO1 ? b1 : b0) + cnOff);
    // ===== [v2140] Stage 4 标量散列的 8 B 对打包开关（唯一变量）=====
    //   打开条件（全部成立才打包）：非 kW 家族（⇒ `qInO0 == nqA`、四面都在 o0 且相邻、`stB == 0`）、
    //   非 c3 的 `f16s` 半精度面、非 halo 档、四个查询面都在 o0。
    //   这四档之外一律走父包逐面 4 B 存 ⇒ c3（`f16s`）、kW 溢出族、halo 族的代码路径**逐字节不变**。
    //   GM 字节布局一字未改：`(sx,sy)` 仍占 `[sxOff, sxOff + 2*planeXY)`；DD==3 的 `(sz,sj)` 占
    //   `[szOff, szOff + 2*pSE)`（DD==2 时 `szOff == sjOff` ⇒ 不打包 `(z,j)`，`sj` 仍是独立面）。
    //   注意：`pSZJ/pQZJ` 在 DD==2 下与 `sjOff/qjOff` 同址，只在 `DD == 3` 里使用。
    const bool pkP = (!kW) && (!f16s) && (!haloG) && (!qxInO1) && (!qyInO1) && (!qjInO1) && (!cnInO1);
    __gm__ int64_t *pSXY = reinterpret_cast<__gm__ int64_t *>(b0 + sxOff);
    __gm__ int64_t *pSZJ = reinterpret_cast<__gm__ int64_t *>(b0 + szOff);
    __gm__ int64_t *pQXY = reinterpret_cast<__gm__ int64_t *>(b0 + qxOff);
    __gm__ int64_t *pQZJ = reinterpret_cast<__gm__ int64_t *>(b0 + qzOff);
""",
"E2"))


# --------------------------------------------- E3 成段 DMA 用的 float 视图
REPL.append((
"""    gCN.SetGlobalBuffer(pCN);
""",
"""    gCN.SetGlobalBuffer(pCN);
    GlobalTensor<float> gSXY, gSZJ, gQXY, gQZJ;   // [v2140] 8 B 对记录的 float 视图（成段 DMA 用）
    gSXY.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + sxOff));
    gSZJ.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + szOff));
    gQXY.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + qxOff));
    gQZJ.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(b0 + qzOff));
""",
"E3"))


# ------------------------------------------ E4 阶段 4 点散列：3/4 存 -> 2 存
REPL.append((
"""            if (f16s) {                               // [v2102] 半精度面（仅 D=2/fp16 档）；fp32 档一字未动
                hSX[(uint32_t)dst] = RadiusHalfFromFloat<half>(vx);
                hSY[(uint32_t)dst] = RadiusHalfFromFloat<half>(vy);
            } else {
                pSX[(uint32_t)dst] = vx;
                pSY[(uint32_t)dst] = vy;
            }
            if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
            pSJ[(uint32_t)dst] = fj;
""",
"""            // [v2140] 唯一变量：`pkP` 档把 3 存（DD==2）/ 4 存（DD==3）压成 2 存。
            if (pkP) {
                pSXY[(uint32_t)dst] = RadiusPack2F(vx, vy);
                if (DD == 3) {
                    pSZJ[(uint32_t)dst] = RadiusPack2F(vz, fj);
                } else {
                    pSJ[(uint32_t)dst] = fj;
                }
            } else if (f16s) {                        // [v2102] 半精度面（仅 D=2/fp16 档）；其余档一字未动
                hSX[(uint32_t)dst] = RadiusHalfFromFloat<half>(vx);
                hSY[(uint32_t)dst] = RadiusHalfFromFloat<half>(vy);
                pSJ[(uint32_t)dst] = fj;
            } else {
                pSX[(uint32_t)dst] = vx;
                pSY[(uint32_t)dst] = vy;
                if (DD == 3) { pSZ[(uint32_t)dst] = vz; }
                pSJ[(uint32_t)dst] = fj;
            }
""",
"E4"))


# ---------------------------------------- E5 阶段 4 查询散列：4 存 -> 2 存
REPL.append((
"""            pQX[(uint32_t)dst] = vx;
            pQY[(uint32_t)dst] = vy;
            if (DD == 3) { pQZ[(uint32_t)dst] = vz; }
            pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);
""",
"""            if (pkP) {                                // [v2140] 同上：2 存（DD==3 时 `(z,j)` 成一对）
                pQXY[(uint32_t)dst] = RadiusPack2F(vx, vy);
                if (DD == 3) {
                    pQZJ[(uint32_t)dst] = RadiusPack2F(vz, (float)(int32_t)(st + t));
                } else {
                    pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);
                }
            } else {
                pQX[(uint32_t)dst] = vx;
                pQY[(uint32_t)dst] = vy;
                if (DD == 3) { pQZ[(uint32_t)dst] = vz; }
                pQJ[(uint32_t)dst] = (float)(int32_t)(st + t);
            }
""",
"E5"))


# --------------------------- E6 8i 坡道重建 + 分块常数（阶段 5 每核状态之前）
REPL.append((
"""    int32_t sCell[27]; int32_t sCnt[27];
""",
"""    // ===== [v2140] 阶段 5 的解交错坡道：复用已死的 `cidTabI`（阶段 4 之后再无读者）=====
    //   DD==2 下 `RadiusCsrGatherTab` 造出来的本来就是 `8i`，无需重建；DD==3 下阶段 2 造的是 `12i`
    //   （给 `RadiusCsrCidPlanesF` 解 3 维元组用），这里重建成 `8i` 供 8 B 对记录解交错。
    if (pkP && (DD == 3)) {
        RadiusCsrGatherTab(2, cidTabI, u.row32, (int32_t)RadiusCsrUB<DD>::pblk);
    }
    const int32_t PKD = pkP ? (int32_t)RadiusCsrUB<DD>::pblk : 1;   // 每块 8 B 记录条数（= 坡道长度）
    int32_t sCell[27]; int32_t sCnt[27];
""",
"E6"))


# --------------------------------------- E7 池装填：逐面 DMA -> 对记录 DMA + Gather
REPL.append((
"""                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
""",
"""                if (pkP) {
                    // [v2140] 对记录成段 DMA -> 两次 `Gather` 解交错（`cidTabI` = `8i` 坡道）。
                    //   段长超 `PKD` 条按块切（staging = `u.raw`，2*PKD lane = 1024 float <= 1536）。
                    for (int32_t o = 0; o < ccnt; o += PKD) {
                        int32_t ch = ccnt - o;
                        if (ch > PKD) { ch = PKD; }
                        DataCopyPad(u.raw, gSXY[(uint32_t)(cstart + o)],
                                    {1u, (uint32_t)(ch * 8), 0u, 0u, 0u}, padF);
                        PipeBarrier<PIPE_ALL>();            // MTE2 落地 -> V 读 staging
                        Gather(u.ppx[wr + o], u.raw, cidTab, 0u, (uint32_t)ch);
                        Gather(u.ppy[wr + o], u.raw, cidTab, 4u, (uint32_t)ch);
                        PipeBarrier<PIPE_ALL>();            // V 读完 staging -> 下一块 MTE2 覆写
                    }
                    if (DD == 3) {
                        for (int32_t o = 0; o < ccnt; o += PKD) {
                            int32_t ch = ccnt - o;
                            if (ch > PKD) { ch = PKD; }
                            DataCopyPad(u.raw, gSZJ[(uint32_t)(cstart + o)],
                                        {1u, (uint32_t)(ch * 8), 0u, 0u, 0u}, padF);
                            PipeBarrier<PIPE_ALL>();
                            Gather(u.ppz[wr + o], u.raw, cidTab, 0u, (uint32_t)ch);
                            Gather(u.ppj[wr + o], u.raw, cidTab, 4u, (uint32_t)ch);
                            PipeBarrier<PIPE_ALL>();
                        }
                    } else {
                        DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                    }
                } else {
                DataCopyPad(u.ppx[wr], gSX[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.ppy[wr], gSY[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.ppz[wr], gSZ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.ppj[wr], gSJ[(uint32_t)cstart], {1u, (uint32_t)(ccnt * 4), 0u, 0u, 0u}, padF);
                }
""",
"E7"))


# --------------------- E8 主路径逐 qblk 查询装填（`= [v2041] 查询维批处理` 之前那一段）
REPL.append((
"""                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                // ===== [v2041] 查询维批处理""",
"""                if (pkP) {
                    // [v2140] 查询面同样按 8 B 对装：1~2 次成段 DMA + `Gather` 解交错（`qm <= qblk = 128`）
                    DataCopyPad(u.raw, gQXY[(uint32_t)qbase], {1u, (uint32_t)(qm * 8), 0u, 0u, 0u}, padF);
                    if (DD == 3) {
                        DataCopyPad(u.raw[256], gQZJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 8), 0u, 0u, 0u}, padF);
                    }
                    PipeBarrier<PIPE_ALL>();
                    Gather(u.qcb[0], u.raw, cidTab, 0u, (uint32_t)qm);
                    Gather(u.qcb[RadiusCsrUB<DD>::qblk], u.raw, cidTab, 4u, (uint32_t)qm);
                    if (DD == 3) {
                        Gather(u.qcb[2 * RadiusCsrUB<DD>::qblk], u.raw[256], cidTab, 0u, (uint32_t)qm);
                        Gather(u.qif, u.raw[256], cidTab, 4u, (uint32_t)qm);
                    } else {
                        DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    }
                } else {
                    DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    if (DD == 3) {
                        DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    }
                    DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                PipeBarrier<PIPE_ALL>();
                // ===== [v2041] 查询维批处理""",
"E8"))


# ------------------------------ E9 `real > 0` 小池兜底臂的逐 qblk 查询装填
REPL.append((
"""                DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                if (DD == 3) {
                    DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {""",
"""                if (pkP) {
                    // [v2140] 兜底臂（小池/稀疏格）同样按 8 B 对装读取（本臂此前的 `u.raw` 无占用）
                    DataCopyPad(u.raw, gQXY[(uint32_t)qbase], {1u, (uint32_t)(qm * 8), 0u, 0u, 0u}, padF);
                    if (DD == 3) {
                        DataCopyPad(u.raw[256], gQZJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 8), 0u, 0u, 0u}, padF);
                    }
                    PipeBarrier<PIPE_ALL>();
                    Gather(u.qcb[0], u.raw, cidTab, 0u, (uint32_t)qm);
                    Gather(u.qcb[RadiusCsrUB<DD>::qblk], u.raw, cidTab, 4u, (uint32_t)qm);
                    if (DD == 3) {
                        Gather(u.qcb[2 * RadiusCsrUB<DD>::qblk], u.raw[256], cidTab, 0u, (uint32_t)qm);
                        Gather(u.qif, u.raw[256], cidTab, 4u, (uint32_t)qm);
                    } else {
                        DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    }
                } else {
                    DataCopyPad(u.qcb[0], gQX[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    DataCopyPad(u.qcb[RadiusCsrUB<DD>::qblk], gQY[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    if (DD == 3) {
                        DataCopyPad(u.qcb[2 * RadiusCsrUB<DD>::qblk], gQZ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                    }
                    DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
                PipeBarrier<PIPE_ALL>();
                for (int32_t q = 0; q < qm; ++q) {""",
"E9"))


# ------------------------- E10 `real <= 0` 臂只读 `qif`（DD==3 时 j 在对平面里）
REPL.append((
"""                const int32_t qbase = qLo + qp;
                DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
""",
"""                const int32_t qbase = qLo + qp;
                if (pkP && (DD == 3)) {          // [v2140] DD==3 的 j 与 z 同对 => 取对记录再解交错
                    DataCopyPad(u.raw, gQZJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 8), 0u, 0u, 0u}, padF);
                    PipeBarrier<PIPE_ALL>();
                    Gather(u.qif, u.raw, cidTab, 4u, (uint32_t)qm);
                } else {
                    DataCopyPad(u.qif, gQJ[(uint32_t)qbase], {1u, (uint32_t)(qm * 4), 0u, 0u, 0u}, padF);
                }
""",
"E10"))


# ---------------- E11..E15 对平面的 **float 视图索引修正**（记录步长 8 B = 2 个 float 元素）
#   `gSXY` 是 `GlobalTensor<float>`（元素步长 4 B），而对平面按 8 B 记录排
#   => 第 k 条记录起始于**元素号 2k**。漏乘 2 会让 DMA 从半程偏移起读（v2140 第一版就是这个错，
#   被 `build/v2140_verify.py --only 2` 的 `B == P` 逐字节对拍当场抓住，43 例里 23 例报错）。
for _old, _exp in (
    ("DataCopyPad(u.raw, gSXY[(uint32_t)(cstart + o)],", 1),
    ("DataCopyPad(u.raw, gSZJ[(uint32_t)(cstart + o)],", 1),
    ("DataCopyPad(u.raw, gQXY[(uint32_t)qbase],", 2),
    ("DataCopyPad(u.raw[256], gQZJ[(uint32_t)qbase],", 2),
    ("DataCopyPad(u.raw, gQZJ[(uint32_t)qbase],", 1),
):
    _new = _old.replace("(uint32_t)(cstart + o)", "(uint32_t)(2 * (cstart + o))")
    _new = _new.replace("(uint32_t)qbase", "(uint32_t)(2 * qbase)")
    REPL.append((_old, _new, "E11+%d" % _exp, _exp))

out = src
for item in REPL:
    old, new, tag = item[0], item[1], item[2]
    exp = item[3] if len(item) > 3 else 1
    n = out.count(old)
    if n != exp:
        print("FAIL %s: hits=%d (expect %d)" % (tag, n, exp))
        sys.exit(1)
    out = out.replace(old, new, exp)
    print("ok   %s  x%d (+%d B)" % (tag, exp, len(new) - len(old)))

P.write_text(out, encoding="utf-8", newline="\n")
print("wrote %s  bytes %d -> %d" % (P, len(src.encode("utf-8")), len(out.encode("utf-8"))))
