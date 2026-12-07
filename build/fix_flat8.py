# -*- coding: utf-8 -*-
"""v2292-flat-idx-4k：一次性解除 4 个容量瓶颈（继承 v2277-flat-idx 全绿内核）。

改动（全部在 ops/radius/v2292-flat-idx-4k/op_kernel/radius.cpp 的 RadiusFlatIdx2 体内）：
  [1] RCAP 2048 -> 4096（resX/resY/resJ 实有 4096 槽），且 P2 改为"先 compaction 到 2048 宽
      中转、拿到真实 got 再判容量" => 有效点上限 1528 -> 4088。
  [2] 池谓词按 PCK=2048 分块（resX 可 4096 而 tA/tB 只有 2048），逐块 compaction 进 pool*。
  [3] PP 512 -> 1024（poolJ/poolX/poolY 实有 1024 槽），NB 4 -> 2（NB*PP 仍 2048，UB 零增长）；
      gathJ 512 -> 1024 槽，挪到 [136704,140800) 空穴。
  [4] P3 改成"装满即先冲一遍 P5"的两层循环 => QCAP 不再是 m 的上界，nqc 永不溢出。
  [5] 门控 n/m 上限 30720 -> 65536。

用法： python -B build/fix_flat8.py [--apply]
不带 --apply 只做演练（打印每个 hunk 的命中次数）。
"""
import io
import os
import sys

P = os.path.join('ops', 'radius', 'v2292-flat-idx-4k', 'op_kernel', 'radius.cpp')

HUNKS = []


def h(name, old, new):
    HUNKS.append((name, old, new))


# ---------------------------------------------------------------- [1] 常量
h('C1-consts',
  """    const int32_t PP = 512;                      // 子格池宽（8 的倍数）
    const int32_t NB = 4;                        // 一次并行查询数（NB*PP = 2048）
    const int32_t PBLK = 512;
    const int32_t QCAP = 1024;
    const int32_t RCAP = 2048;   // >= 1528 才不会让下面那句保守安检误报
""",
  """    const int32_t PP = 1024;                     // 子格池宽：poolJ/poolX/poolY 实有 1024 槽
    const int32_t NB = 2;                        // 一次并行查询数（NB*PP = 2048，UB 零增长）
    const int32_t PBLK = 512;
    const int32_t QCAP = 1024;                   // qLx/qLy 宽；装满先冲 P5，m 再无上界
    const int32_t RCAP = 4096;                   // resX/resY/resJ 实有 4096 槽
    const int32_t PCK = 2048;                    // 池谓词分块宽（tA/tB 只有 2048）
""")

# ---------------------------------------------------------------- [2] 门控
h('C2-gate',
  "    if (n < 4096 || n > 30720 || m < 512 || m > 30720) { return false; }\n",
  "    if (n < 4096 || n > 65536 || m < 512 || m > 65536) { return false; }\n")

# ---------------------------------------------------------------- [3] 平面长度
h('C3-tA-tB',
  """    LocalTensor<float>   tA   {TPosition::VECCALC, 111616, RCAP};
    LocalTensor<float>   tB   {TPosition::VECCALC, 119808, RCAP};
""",
  """    LocalTensor<float>   tA   {TPosition::VECCALC, 111616, 2048};   // 实有 2048：分块用 PCK
    LocalTensor<float>   tB   {TPosition::VECCALC, 119808, 2048};
""")

h('C4-gathJ',
  "    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};\n",
  "    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 136704, 1024};  // 随 PP=1024 挪进空穴\n")

# ---------------------------------------------------------------- [4] 坡道铺满 PP
h('C5-ramp',
  """    for (int32_t t = 0; t < PBLK; ++t) {
        r8x.SetValue((uint32_t)t, t * 8);
        r8y.SetValue((uint32_t)t, t * 8 + 4);
        idx0.SetValue((uint32_t)t, t);
        rampP.SetValue((uint32_t)t, t * 4);
    }
""",
  """    for (int32_t t = 0; t < PP; ++t) {           // PP=1024 > PBLK=512：rampP 要铺满一整块
        rampP.SetValue((uint32_t)t, t * 4);
        if (t < PBLK) {
            r8x.SetValue((uint32_t)t, t * 8);
            r8y.SetValue((uint32_t)t, t * 8 + 4);
            idx0.SetValue((uint32_t)t, t);
        }
    }
""")

# ---------------------------------------------------------------- [5] P2：got 级容量
h('C6-P2',
  """        if (nRes + cnt + 8 > RCAP) { over = true; continue; }
        uint64_t nhv = 0;
        RADIUS_RGM(resX[(uint32_t)nRes], ddx, cnt, nhv);
        const int32_t got = (int32_t)nhv;
        RADIUS_RGM(resY[(uint32_t)nRes], ddy, cnt, nhv);
        Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)st, cnt);
        PipeBarrier<PIPE_V>();
        RADIUS_RGM(resJ[(uint32_t)nRes], tB.ReinterpretCast<int32_t>(), cnt, nhv);
        PipeBarrier<PIPE_ALL>();
""",
  """        // [v2292 FIX] 先 compaction 到中转平面、拿到真实 got 再判容量：旧版按 cnt(=512) 预留，
        //   有效上限被腰斩成 RCAP-520=1528。现在上限 = RCAP-8 = 4088（2.67×）。
        uint64_t nhv = 0;
        RADIUS_RGM(tC, ddx, cnt, nhv);
        const int32_t got = (int32_t)nhv;
        if (nRes + got + 8 > RCAP) { over = true; continue; }
        RADIUS_RGM(tA, ddy, cnt, nhv);
        Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)st, cnt);
        PipeBarrier<PIPE_V>();
        RADIUS_RGM(resJ[(uint32_t)nRes], tB.ReinterpretCast<int32_t>(), cnt, nhv);
        PipeBarrier<PIPE_V>();
        if (got > 0) {
            const int32_t got8 = (got + 7) & ~7;
            Adds(resX[(uint32_t)nRes], tC, 0.0f, got8);
            Adds(resY[(uint32_t)nRes], tA, 0.0f, got8);
        }
        PipeBarrier<PIPE_ALL>();
""")

# ---------------------------------------------------------------- [6] P3 两层循环（头）
P3_OLD_HEAD = """    // ---------- P3: 查询归组到本核矩形 ----------
    int32_t nqc = 0;
    for (int64_t st = 0; st < m; st += PBLK) {
        int32_t cnt = (int32_t)((m - st < (int64_t)PBLK) ? (m - st) : (int64_t)PBLK);
        RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.y, st, cnt);
        PipeBarrier<PIPE_V>();
        Gather(ddx, u.raw, r8x.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        Gather(ddy, u.raw, r8y.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        // [v2277 FIX] 归核必须左闭右开 [lo,hi)：双闭时 x==X0 会被核 c-1 与 c 同时认领，
        //   两核各自按**不同的点池**算 first-K 再写同一行 => 后写者覆盖，结果随核调度漂移。
        Adds(tA, ddx, -qx0, cnt);            // x >= lo
        Adds(tB, ddx, -qx1, cnt);            // x <  hi
        PipeBarrier<PIPE_V>();
        CompareScalar(mkA, tA, 0.0f, CMPMODE::GE, (uint32_t)cnt);
        CompareScalar(mkB, tB, 0.0f, CMPMODE::LT, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();
        Adds(tA, ddy, -qy0, cnt);
        Adds(tB, ddy, -qy1, cnt);
        PipeBarrier<PIPE_V>();
        CompareScalar(mkC, tA, 0.0f, CMPMODE::GE, (uint32_t)cnt);
        CompareScalar(mkD, tB, 0.0f, CMPMODE::LT, (uint32_t)cnt);
        PipeBarrier<PIPE_ALL>();
        RadiusFlatAnd4(u.msk, mkA, mkB, mkC, mkD, cnt);
        PipeBarrier<PIPE_ALL>();
        if (nqc + cnt + 8 > QCAP) { over = true; continue; }
        uint64_t nhv = 0;
        RADIUS_RGM(qLx[(uint32_t)nqc], ddx, cnt, nhv);
        const int32_t got = (int32_t)nhv;
        RADIUS_RGM(qLy[(uint32_t)nqc], ddy, cnt, nhv);
        Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)st, cnt);
        PipeBarrier<PIPE_V>();
        RADIUS_RGM(qiL[(uint32_t)nqc], tB.ReinterpretCast<int32_t>(), cnt, nhv);
        PipeBarrier<PIPE_ALL>();
        const int32_t qEnd = (nqc + got + 7) & ~7;
        for (int32_t t = nqc + got; t < qEnd; ++t) {
            qLx.SetValue((uint32_t)t, PSN);
            qLy.SetValue((uint32_t)t, PSN);
            qiL.SetValue((uint32_t)t, (int32_t)-1);
        }
        nqc = qEnd;
        PipeBarrier<PIPE_V>();
    }
    if (!over && nqc > 0)
"""

P3_NEW_HEAD = """    // ---------- P3: 查询归组到本核矩形（装满即先冲一遍 P5，nqc 永不溢出）----------
    //   [v2292 FIX] 旧版 `nqc + cnt + 8 > QCAP` 直接 over=true ⇒ 每核 >504 条查询就整核回退，
    //   而 c4 的 m 大 ⇒ 必中。现在改为两层循环：内层攒查询，攒不下就外层跑一遍 P5 再续。
    int32_t nqc = 0;
    int64_t stq = 0;
    for (;;) {
        while (stq < m) {
            const int32_t cnt = (int32_t)((m - stq < (int64_t)PBLK) ? (m - stq) : (int64_t)PBLK);
            RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.y, stq, cnt);
            PipeBarrier<PIPE_V>();
            Gather(ddx, u.raw, r8x.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
            Gather(ddy, u.raw, r8y.ReinterpretCast<uint32_t>(), 0, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            // [v2277 FIX] 归核必须左闭右开 [lo,hi)：双闭时 x==X0 会被核 c-1 与 c 同时认领，
            //   两核各自按**不同的点池**算 first-K 再写同一行 => 后写者覆盖，结果随核调度漂移。
            Adds(tA, ddx, -qx0, cnt);            // x >= lo
            Adds(tB, ddx, -qx1, cnt);            // x <  hi
            PipeBarrier<PIPE_V>();
            CompareScalar(mkA, tA, 0.0f, CMPMODE::GE, (uint32_t)cnt);
            CompareScalar(mkB, tB, 0.0f, CMPMODE::LT, (uint32_t)cnt);
            PipeBarrier<PIPE_V>();
            Adds(tA, ddy, -qy0, cnt);
            Adds(tB, ddy, -qy1, cnt);
            PipeBarrier<PIPE_V>();
            CompareScalar(mkC, tA, 0.0f, CMPMODE::GE, (uint32_t)cnt);
            CompareScalar(mkD, tB, 0.0f, CMPMODE::LT, (uint32_t)cnt);
            PipeBarrier<PIPE_ALL>();
            RadiusFlatAnd4(u.msk, mkA, mkB, mkC, mkD, cnt);
            PipeBarrier<PIPE_ALL>();
            // got 级容量判据：装不下就先回外层跑 P5，再重读本块（stq 不推进，一块都不丢）
            uint64_t nhv = 0;
            RADIUS_RGM(tC, ddx, cnt, nhv);
            const int32_t got = (int32_t)nhv;
            if (got + 8 > QCAP) { over = true; break; }     // 不可达（got<=cnt<=512）
            if (nqc + got + 8 > QCAP) { break; }
            RADIUS_RGM(tA, ddy, cnt, nhv);
            Adds(tB.ReinterpretCast<int32_t>(), idx0, (int32_t)stq, cnt);
            PipeBarrier<PIPE_V>();
            RADIUS_RGM(qiL[(uint32_t)nqc], tB.ReinterpretCast<int32_t>(), cnt, nhv);
            PipeBarrier<PIPE_V>();
            if (got > 0) {
                const int32_t got8 = (got + 7) & ~7;
                Adds(qLx[(uint32_t)nqc], tC, 0.0f, got8);
                Adds(qLy[(uint32_t)nqc], tA, 0.0f, got8);
            }
            PipeBarrier<PIPE_ALL>();
            const int32_t qEnd = (nqc + got + 7) & ~7;
            for (int32_t t = nqc + got; t < qEnd; ++t) {
                qLx.SetValue((uint32_t)t, PSN);
                qLy.SetValue((uint32_t)t, PSN);
                qiL.SetValue((uint32_t)t, (int32_t)-1);
            }
            nqc = qEnd;
            stq += PBLK;
            PipeBarrier<PIPE_V>();
        }
        if (over) { break; }
        if (nqc > 0) {
"""
h('C7-P3-head', P3_OLD_HEAD, P3_NEW_HEAD)

# ---------------------------------------------------------------- [7] P3 两层循环（尾）
h('C8-P3-tail',
  """    }
#undef RADIUS_RGM
""",
  """    }
            nqc = 0;
        }
        if (stq >= m) { break; }
    }
#undef RADIUS_RGM
""")

# ---------------------------------------------------------------- [9] 池谓词分块
h('C9-pool',
  """        uint64_t npv = 0;
        if (nRes > 0) {
            Adds(tA, resX, -bx0, nRes);           // 池盒双闭：r 邻域必须超集，改开区间会漏点
            PipeBarrier<PIPE_V>();
            Mins(tA, tA, 0.0f, nRes);
            Adds(tB, resX, -bx1, nRes);
            PipeBarrier<PIPE_V>();
            Maxs(tB, tB, 0.0f, nRes);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, nRes);
            PipeBarrier<PIPE_V>();
            Adds(tB, resY, -by0, nRes);
            PipeBarrier<PIPE_V>();
            Mins(tB, tB, 0.0f, nRes);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, nRes);
            PipeBarrier<PIPE_V>();
            Adds(tB, resY, -by1, nRes);
            PipeBarrier<PIPE_V>();
            Maxs(tB, tB, 0.0f, nRes);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, nRes);
            PipeBarrier<PIPE_V>();
            CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nRes);
            PipeBarrier<PIPE_V>();
            RADIUS_RGM(tC, resX, nRes, npv);      // [v2277 FIX] 先落 2048 宽中转：poolX 只有 PP
            PipeBarrier<PIPE_V>();
        }
        const int32_t nPool = (int32_t)npv;
        if (nPool > PP) { over = true; continue; }   // 判在前，池区永不越界
        if (nRes > 0) {
            if (nPool > 0) { Adds(poolX, tC, 0.0f, (int32_t)((nPool + 7) & ~7)); }
            RADIUS_RGM(poolY, resY, nRes, npv);
            RADIUS_RGM(poolJ, resJ, nRes, npv);
        }
""",
  """        // [v2292 FIX] 池谓词按 PCK=2048 分块：resX/resY 有 4096 槽而 tA/tB 只有 2048。
        //   逐块 compaction 进 pool*（跨块顺序不变 ⇒ first-K 语义不变）；越 PP 先判后写。
        int32_t nPool = 0;
        bool poolOver = false;
        for (int32_t o = 0; o < nRes; o += PCK) {
            const int32_t cn = ((nRes - o) < PCK) ? (nRes - o) : PCK;
            Adds(tA, resX[(uint32_t)o], -bx0, cn);    // 池盒双闭：r 邻域必须超集，开区间会漏点
            PipeBarrier<PIPE_V>();
            Mins(tA, tA, 0.0f, cn);
            Adds(tB, resX[(uint32_t)o], -bx1, cn);
            PipeBarrier<PIPE_V>();
            Maxs(tB, tB, 0.0f, cn);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, cn);
            PipeBarrier<PIPE_V>();
            Adds(tB, resY[(uint32_t)o], -by0, cn);
            PipeBarrier<PIPE_V>();
            Mins(tB, tB, 0.0f, cn);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, cn);
            PipeBarrier<PIPE_V>();
            Adds(tB, resY[(uint32_t)o], -by1, cn);
            PipeBarrier<PIPE_V>();
            Maxs(tB, tB, 0.0f, cn);
            PipeBarrier<PIPE_V>();
            Add(tA, tA, tB, cn);
            PipeBarrier<PIPE_V>();
            CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cn);
            PipeBarrier<PIPE_ALL>();
            uint64_t gv = 0;
            RADIUS_RGM(tA, resX[(uint32_t)o], cn, gv);  // 谓词已结束，tA 空出来当中转
            const int32_t gc = (int32_t)gv;
            const int32_t gc8 = (gc + 7) & ~7;
            if (gc > 0) {
                if (nPool + gc8 > PP) { poolOver = true; break; }
                PipeBarrier<PIPE_V>();
                Adds(poolX[(uint32_t)nPool], tA, 0.0f, gc8);
                RADIUS_RGM(tB, resY[(uint32_t)o], cn, gv);
                PipeBarrier<PIPE_V>();
                Adds(poolY[(uint32_t)nPool], tB, 0.0f, gc8);
                RADIUS_RGM(tB, resJ[(uint32_t)o], cn, gv);
                PipeBarrier<PIPE_V>();
                Adds(poolJ[(uint32_t)nPool], tB.ReinterpretCast<int32_t>(), (int32_t)0, gc8);
                PipeBarrier<PIPE_V>();
                for (int32_t t = nPool + gc; t < nPool + gc8; ++t) {
                    poolX.SetValue((uint32_t)t, PSN);
                    poolY.SetValue((uint32_t)t, -PSN);
                    poolJ.SetValue((uint32_t)t, (int32_t)-1);
                }
                nPool += gc8;
            }
            PipeBarrier<PIPE_V>();
        }
        if (poolOver) { over = true; continue; }
""")

src = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in src, 'source already has CR'

for name, old, new in HUNKS:
    c = src.count(old)
    print('%-12s hits=%d  (old %d B -> new %d B, delta %+d)' % (name, c, len(old), len(new), len(new) - len(old)))
    assert c == 1, 'hunk %s hit %d times' % (name, c)

if '--apply' not in sys.argv:
    print('DRY RUN (no apply)')
    sys.exit(0)

for name, old, new in HUNKS:
    src = src.replace(old, new, 1)

assert '\r' not in src
io.open(P, 'w', encoding='utf-8', newline='\n').write(src)
b = io.open(P, 'rb').read()
print('written %d B  CRLF=%d  BOM=%s' % (len(b), b.count(b'\r\n'), b[:3] == b'\xef\xbb\xbf'))
