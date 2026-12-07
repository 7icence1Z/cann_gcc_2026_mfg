# -*- coding: utf-8 -*-
"""v2277-flat-idx 真机硬伤修复（lead 910B4 审核 6 条）。

1. P2/P3 点表装载：DataCopy + PipeBarrier<PIPE_V> 不等 MTE2，且 cnt%4 时 cnt*2 float 非 32 B
   -> 改用 RadiusCsrLoadPts<2,false>（内置 DataCopyPad 尾 + MTE2_V SetFlag/WaitFlag）。
2. 相邻向量读写补 PipeBarrier<PIPE_V>（AGENTS.md 4.2 纪律 0）。
3. poolX 只有 PP=512 float，nPool>PP 时旧码先踩 poolY 再判 -> 先落 tC(2048) 再判再搬。
4. 查询归核/归子格改左闭右开 [lo,hi)：双闭区间会让边界查询被两核/两子格重复认领并互斥写同一行。
   点池盒与池盒保持双闭（池必须是 r 邻域的超集，改开区间会漏点）。
5. VOTE：GM 标量读换 DataCopy 进 UB；复原只让 bidI==0 做。
6. 4 文件 <= 386000 B、CRLF=0、BOM=0。
"""
import io
import sys

P = r'ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in s, 'CRLF in source'
base_len = len(s)
applied = []


def rep(old, new, tag):
    global s
    n = s.count(old)
    assert n == 1, '[%s] match count = %d' % (tag, n)
    s = s.replace(old, new, 1)
    applied.append(tag)


# ---------- 0. 4 掩码按位与的小工具（父包 RadiusCellRows L1759 同法，真机 8/8 验过）----------
rep(
"""template <typename SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {""",
"""// [v2277 FIX] 四张 0/1 位图按 int64 字合并（父包 RadiusCellRows 同法，真机验过；位序因此无关）
__aicore__ inline void RadiusFlatAnd4(LocalTensor<uint8_t> d, LocalTensor<uint8_t> ma, LocalTensor<uint8_t> mb,
                                      LocalTensor<uint8_t> mc, LocalTensor<uint8_t> me, int32_t cnt) {
    LocalTensor<int64_t> wd = d.ReinterpretCast<int64_t>();
    LocalTensor<int64_t> wa = ma.ReinterpretCast<int64_t>();
    LocalTensor<int64_t> wb = mb.ReinterpretCast<int64_t>();
    LocalTensor<int64_t> wc = mc.ReinterpretCast<int64_t>();
    LocalTensor<int64_t> we = me.ReinterpretCast<int64_t>();
    for (int32_t w = 0; w < ((cnt + 63) >> 6); ++w) {
        wd.SetValue((uint32_t)w, wa.GetValue((uint32_t)w) & wb.GetValue((uint32_t)w)
                                 & wc.GetValue((uint32_t)w) & we.GetValue((uint32_t)w));
    }
}

template <typename SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusFlatIdx2(const RadiusCoreArgs &a, SyncFn syncAll) {""",
    'helper')

# ---------- 1. 删掉两条不再使用的 GM 视图（改走 RadiusCsrLoadPts）----------
rep(
"""    GlobalTensor<float> gXP, gYP;
    gXP.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x));
    gYP.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y));
""", "", 'drop-gmviews')

# ---------- 2. 掩码平面声明（[136192,136704) 落在本臂不用的 u.tmp 窗口内，32 B 对齐）----------
rep(
"""    LocalTensor<int32_t> rqi  {TPosition::VECCALC, 156672, NB};""",
"""    LocalTensor<uint8_t> mkA  {TPosition::VECCALC, 136192, 128};
    LocalTensor<uint8_t> mkB  {TPosition::VECCALC, 136320, 128};
    LocalTensor<uint8_t> mkC  {TPosition::VECCALC, 136448, 128};
    LocalTensor<uint8_t> mkD  {TPosition::VECCALC, 136576, 128};
    LocalTensor<int32_t> rqi  {TPosition::VECCALC, 156672, NB};""",
    'mask-planes')

# ---------- 3. 标量造坡道 -> 向量 Adds 之间补屏障 ----------
rep(
"""    for (int32_t q = 1; q < NB; ++q) { Adds(rampP[q * PP], rampP, (int32_t)0, PP); }""",
"""    PipeBarrier<PIPE_ALL>();
    for (int32_t q = 1; q < NB; ++q) { Adds(rampP[q * PP], rampP, (int32_t)0, PP); }""",
    'ramp-barrier')

# ---------- 4. P2 装载 + 谓词屏障（点池盒保持双闭）----------
rep(
"""        DataCopy(u.raw, gXP[(uint32_t)(st * 2)], (uint32_t)(cnt * 2));
        PipeBarrier<PIPE_V>();""",
"""        RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.x, st, cnt);
        PipeBarrier<PIPE_V>();""",
    'p2-load')

rep(
"""        Adds(tA, ddx, -px0, cnt); Mins(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -px1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -py0, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -py1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();""",
"""        Adds(tA, ddx, -px0, cnt);            // x-lo
        PipeBarrier<PIPE_V>();
        Mins(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -px1, cnt);            // x-hi
        PipeBarrier<PIPE_V>();
        Maxs(tB, tB, 0.0f, cnt);
        PipeBarrier<PIPE_V>();
        Add(tA, tA, tB, cnt);
        PipeBarrier<PIPE_V>();
        Adds(tB, ddy, -py0, cnt);            // y-lo
        PipeBarrier<PIPE_V>();
        Mins(tB, tB, 0.0f, cnt);
        PipeBarrier<PIPE_V>();
        Add(tA, tA, tB, cnt);
        PipeBarrier<PIPE_V>();
        Adds(tB, ddy, -py1, cnt);            // y-hi
        PipeBarrier<PIPE_V>();
        Maxs(tB, tB, 0.0f, cnt);
        PipeBarrier<PIPE_V>();
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();""",
    'p2-pred')

# ---------- 5. P3 装载 + 查询归核改左闭右开 ----------
rep(
"""        DataCopy(u.raw, gYP[(uint32_t)(st * 2)], (uint32_t)(cnt * 2));
        PipeBarrier<PIPE_V>();""",
"""        RadiusCsrLoadPts<2, false>(u.raw, u.halves, a.y, st, cnt);
        PipeBarrier<PIPE_V>();""",
    'p3-load')

rep(
"""        Adds(tA, ddx, -qx0, cnt); Mins(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -qx1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy0, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);
        PipeBarrier<PIPE_V>();""",
"""        // [v2277 FIX] 归核必须左闭右开 [lo,hi)：双闭时 x==X0 会被核 c-1 与 c 同时认领，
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
        PipeBarrier<PIPE_ALL>();""",
    'p3-open')

# ---------- 6. P5 池谓词屏障（池盒保持双闭）+ poolX 溢出先判后写 ----------
rep(
"""            Adds(tA, resX, -bx0, nRes); Mins(tA, tA, 0.0f, nRes);
            Adds(tB, resX, -bx1, nRes); Maxs(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            Adds(tB, resY, -by0, nRes); Mins(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            Adds(tB, resY, -by1, nRes); Maxs(tB, tB, 0.0f, nRes);
            Add(tA, tA, tB, nRes);
            CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nRes);
            PipeBarrier<PIPE_V>();
            RADIUS_RGM(poolX, resX, nRes, npv);
        }
        const int32_t nPool = (int32_t)npv;
        if (nPool > PP) { over = true; continue; }
        if (nRes > 0) {
            RADIUS_RGM(poolY, resY, nRes, npv);
            RADIUS_RGM(poolJ, resJ, nRes, npv);
        }""",
"""            Adds(tA, resX, -bx0, nRes);           // 池盒双闭：r 邻域必须超集，改开区间会漏点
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
            CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nRes);
            PipeBarrier<PIPE_V>();
            RADIUS_RGM(tC, resX, nRes, npv);      // [v2277 FIX] 先落 2048 宽中转：poolX 只有 PP
        }
        const int32_t nPool = (int32_t)npv;
        if (nPool > PP) { over = true; continue; }   // 判在前，池区永不越界
        if (nRes > 0) {
            if (nPool > 0) { Adds(poolX, tC, 0.0f, (int32_t)((nPool + 7) & ~7)); }
            RADIUS_RGM(poolY, resY, nRes, npv);
            RADIUS_RGM(poolJ, resJ, nRes, npv);
        }
        PipeBarrier<PIPE_V>();""",
    'p5-pool')

# ---------- 7. P5 子格归组改左闭右开 ----------
rep(
"""        Adds(tA, qLx, -cx0, nqc); Mins(tA, tA, 0.0f, nqc);
        Adds(tB, qLx, -cx1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy0, nqc); Mins(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nqc);
        PipeBarrier<PIPE_V>();""",
"""        // [v2277 FIX] 子格同样左闭右开：同一核内 x==cx1 会被子格 s 与 s+1 重复认领（两池不同）
        Adds(tA, qLx, -cx0, nqc);
        Adds(tB, qLx, -cx1, nqc);
        PipeBarrier<PIPE_V>();
        CompareScalar(mkA, tA, 0.0f, CMPMODE::GE, (uint32_t)nqc);
        CompareScalar(mkB, tB, 0.0f, CMPMODE::LT, (uint32_t)nqc);
        PipeBarrier<PIPE_V>();
        Adds(tA, qLy, -cy0, nqc);
        Adds(tB, qLy, -cy1, nqc);
        PipeBarrier<PIPE_V>();
        CompareScalar(mkC, tA, 0.0f, CMPMODE::GE, (uint32_t)nqc);
        CompareScalar(mkD, tB, 0.0f, CMPMODE::LT, (uint32_t)nqc);
        PipeBarrier<PIPE_ALL>();
        RadiusFlatAnd4(u.msk, mkA, mkB, mkC, mkD, nqc);
        PipeBarrier<PIPE_ALL>();""",
    'p5-open')

# ---------- 8. 距离链 Sub/Mul/Add 屏障 ----------
rep(
"""            Sub(ddx, ddx, ddy, tot);
            Mul(ddx, ddx, ddx, tot);
            Gather(ddy, poolY, rampP.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            Gather(tC, selY[(uint32_t)b], rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            PipeBarrier<PIPE_V>();
            Sub(ddy, ddy, tC, tot);
            Mul(ddy, ddy, ddy, tot);
            Add(ddx, ddx, ddy, tot);""",
"""            Sub(ddx, ddx, ddy, tot);
            PipeBarrier<PIPE_V>();
            Mul(ddx, ddx, ddx, tot);
            Gather(ddy, poolY, rampP.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            Gather(tC, selY[(uint32_t)b], rampQ.ReinterpretCast<uint32_t>(), 0, (uint32_t)tot);
            PipeBarrier<PIPE_V>();
            Sub(ddy, ddy, tC, tot);
            PipeBarrier<PIPE_V>();
            Mul(ddy, ddy, ddy, tot);
            PipeBarrier<PIPE_V>();
            Add(ddx, ddx, ddy, tot);""",
    'dist-barriers')

# ---------- 9. gathJ -> rowI 之间补屏障 ----------
rep(
"""                const uint32_t jOf = (uint32_t)(nb * kk8 + q * kk8);
                Adds(rowI[jOf], gathJ, (int32_t)0, kk8);
                if (nh > 0) {
                    Duplicate(rowI[(uint32_t)(q * kk8)], qi, nh8);""",
"""                const uint32_t jOf = (uint32_t)(nb * kk8 + q * kk8);
                PipeBarrier<PIPE_V>();
                Adds(rowI[jOf], gathJ, (int32_t)0, kk8);
                PipeBarrier<PIPE_V>();
                if (nh > 0) {
                    Duplicate(rowI[(uint32_t)(q * kk8)], qi, nh8);""",
    'rowi-barriers')

# ---------- 10. VOTE：GM 标量读换 DataCopy；复原只由核 0 做 ----------
rep(
"""    syncAll();
    int32_t all = 0;
    for (int32_t t = 0; t < 40; ++t) { if (gO0.GetValue((uint32_t)(t * 4)) != 0) { all = 1; } }
    syncAll();
    DataCopy(gO0, sv, 160);
    PipeBarrier<PIPE_ALL>();
    syncAll();""",
"""    syncAll();
    int32_t all = 0;
    // [v2277 FIX] GM 标量读走 DCache，syncAll 后不保证看到别核 MTE3 的写 => 先 DMA 进 UB 再读标量
    LocalTensor<int64_t> flg = tA.ReinterpretCast<int64_t>();
    DataCopy(flg, gO0, 160);
    PipeBarrier<PIPE_ALL>();
    for (int32_t t = 0; t < 40; ++t) { if (flg.GetValue((uint32_t)(t * 4)) != 0) { all = 1; } }
    syncAll();
    if (bidI == 0) { DataCopy(gO0, sv, 160); }
    PipeBarrier<PIPE_ALL>();
    syncAll();""",
    'vote')

new = s
assert '\r' not in new
io.open(P, 'w', encoding='utf-8', newline='\n').write(new)
print('applied:', ' '.join(applied))
print('bytes: %d -> %d (delta %+d)' % (base_len, len(new), len(new) - base_len))
print('CRLF:', new.count('\r\n'), 'BOM:', new.startswith('\ufeff'))
