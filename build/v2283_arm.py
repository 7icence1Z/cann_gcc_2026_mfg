# -*- coding: utf-8 -*-
"""v2283-c6-ubsort 的新臂生成器（幂等）：Pure-UB 2048-lane 早停直扫臂。

从父包 `v2278-c6-rowdirect` 取干净 base（断言 md5），把 `RadiusC6UbSort` 插在
`template <int DD, bool FP16, class SyncFn>` **之前**（同一 `[CORE-BEGIN]..[CORE-END]` 区间 ⇒ 门禁真编译），
并在 `RadiusGlobalCSR` 函数体首行挂一支 `if constexpr`。只写本包自己的 `op_kernel/radius.cpp`（LF）。

本轮（T93 整改）落实的五件事：
  ① `hi` 由 128 扩到 **2048** int32（`GatherMask` 满块可写 2048 个）；
  ② 点加载改成 **1D `DataCopy` + `Gather` 解交错**（真机已验证写法，见本文件 L3922/L517），
     不再用 2D `DataCopyPad(blockLen=4)`（真机会按 32 B 对齐补零，本地 shim 不建模）；
  ③ `ignSame` 截断 bug 修掉（不再提前截 `got`，循环内 `cnt >= kk` 才停）+ 尾部 pad 到 64 倍数
     （`CompareScalar` 的 `calCount` 必须 64 对齐；pad 值 `px=1e30, py=-1e30` ⇒ `d2=inf` 恒不命中）；
  ④ 相邻 UB 向量读写之间逐条插 `PipeBarrier<PIPE_V>()`；
  ⑤ `kk` 全解锁（`1..64`，含 `k%4 != 0`）：**4 查询打包整块写回**（`qi*kk*8 = (qi/4)*32*kk` 恒 32 B 对齐），
     头尾不足 4 条的零头走标量写；`ramp` 改成 8 次 `SetValue` + 倍长 `Adds<int32_t>`（v719 已验证）。

用法：python -B build\v2283_arm.py
"""
import hashlib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2278-c6-rowdirect', 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'ops', 'radius', 'v2283-c6-ubsort', 'op_kernel', 'radius.cpp')
PARENT_MD5 = '1f7dc1a88d490dcbb7f4cbbad4a6c066'

ANCHOR_CSR = '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {'

ARM_REAL = r'''
// ===== [v2283 · 唯一变量] Pure-UB 2048-lane 早停直扫臂 =====
//   ① 点集 x/y 用 1D `DataCopy` + `Gather` 解交错常驻 UB（真机已验证写法）；
//   ② 逐查询 2048-lane 满宽扫，按 id 升序 ⇒ 命中天然 j 升序 ⇒ first-K 取前 kk 个、命中满即早停；
//   ③ `gO0` = (qi / -1)、`gO1` = (j / -1)；`kk%4==0` 走整行 `Cast+DataCopyPad`，
//      任意 `kk` 走 4 查询打包整块写（`qi*kk*8 == (qi/4)*32*kk` 恒 32 B 对齐）；
//   ④ 0 `SyncAll`、0 GM scatter、0 直方图、0 排序、0 池 DMA、0 逐查询排序。
//   UB 峰值 136 192 B <= 188 928 B（全部基址 32 B 对齐）。
__aicore__ inline bool RadiusC6UbSort(const RadiusCoreArgs &a) {
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.n <= 0 || a.n > 8192) { return false; }
    const int32_t kk = (int32_t)a.k;
    if (kk < 1 || kk > 64) { return false; }
    if (!(a.r > 0.0f)) { return false; }               // r == 0 ⇒ 契约全空槽，交老路
    if (a.probe) { return false; }                     // 探针模式（空槽写 (i,-2)）交老路
    if (a.q1 <= a.q0) { return true; }
    const int32_t n = (int32_t)a.n;
    const int32_t pad64 = (n + 63) & ~63;              // CompareScalar 的 calCount 必须 64 倍数
    const float r2 = a.r2;
    // ---- UB 布局（绝对偏移，全部 32 B 对齐）----
    LocalTensor<float>   px (TPosition::VECCALC, 0,      8192);   // 32 KB
    LocalTensor<float>   py (TPosition::VECCALC, 32768,  8192);   // 32 KB
    LocalTensor<float>   dx (TPosition::VECCALC, 65536,  2048);   // 8 KB
    LocalTensor<float>   dy (TPosition::VECCALC, 73728,  2048);   // 8 KB
    LocalTensor<float>   d2 (TPosition::VECCALC, 81920,  2048);   // 8 KB
    LocalTensor<float>   rw (TPosition::VECCALC, 90112,  4096);   // 16 KB 解交错暂存
    LocalTensor<int32_t> rpi(TPosition::VECCALC, 106496, 2048);   // 8 KB Gather 字节偏移 8*i
    LocalTensor<int32_t> rpj(TPosition::VECCALC, 114688, 2048);   // 8 KB GatherMask 源 0..2047
    LocalTensor<int32_t> hi (TPosition::VECCALC, 122880, 2048);   // 8 KB 命中块（满块 2048 个！）
    LocalTensor<uint8_t> mk (TPosition::VECCALC, 131072, 1024);   // 1 KB 位掩码（8192 bit）
    LocalTensor<int32_t> rj (TPosition::VECCALC, 132096, 256);    // 1 KB 行缓冲 j（4*64）
    LocalTensor<int32_t> ri (TPosition::VECCALC, 133120, 256);    // 1 KB 行缓冲 qi
    LocalTensor<int64_t> o64(TPosition::VECCALC, 134144, 256);    // 2 KB 加宽行缓冲
    __gm__ float   *xgp = (__gm__ float *)a.x;
    __gm__ float   *qgp = (__gm__ float *)a.y;
    __gm__ int64_t *op0 = (__gm__ int64_t *)a.o0;
    __gm__ int64_t *op1 = (__gm__ int64_t *)a.o1;
    GlobalTensor<float> gx;
    GlobalTensor<int64_t> gO0;
    GlobalTensor<int64_t> gO1;
    gx.SetGlobalBuffer(xgp);
    gO0.SetGlobalBuffer(op0);
    gO1.SetGlobalBuffer(op1);
    // ---- 两条索引 ramp：8 次 SetValue + 倍长 `Adds<int32_t>`（v719 真机已验证）----
    for (int32_t i = 0; i < 8; ++i) {
        rpj.SetValue((uint32_t)i, i);
        rpi.SetValue((uint32_t)i, i * 8);
    }
    PipeBarrier<PIPE_ALL>();
    for (int32_t L = 8; L < 2048; L <<= 1) {
        Adds(rpj[L], rpj[0], L, (uint32_t)L);
        Adds(rpi[L], rpi[0], L * 8, (uint32_t)L);
    }
    PipeBarrier<PIPE_V>();
    // ---- 点 x/y 解交错常驻：1D DataCopy 到 rw，再 Gather 取偶/奇分量 ----
    for (int32_t p = 0; p < n; p += 1024) {
        int32_t c = n - p;
        if (c > 1024) { c = 1024; }
        const int32_t bulk = c & ~7;                   // DataCopy 长度须 32 B 倍数
        if (bulk > 0) {
            DataCopy(rw, gx[(uint32_t)(p * 2)], (uint32_t)(bulk * 2));
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Gather(px[(uint32_t)p], rw, rpi.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)bulk);
            PipeBarrier<PIPE_V>();
            Gather(py[(uint32_t)p], rw, rpi.template ReinterpretCast<uint32_t>(), 4u, (uint32_t)bulk);
            PipeBarrier<PIPE_V>();
        }
        if (bulk < c) {
            for (int32_t t = bulk; t < c; ++t) {
                px.SetValue((uint32_t)(p + t), xgp[(int64_t)(p + t) * 2]);
                py.SetValue((uint32_t)(p + t), xgp[(int64_t)(p + t) * 2 + 1]);
            }
            PipeBarrier<PIPE_ALL>();
        }
    }
    // ---- 尾部 pad 到 64 倍数（1e30 平方溢出 inf ⇒ 恒不命中）----
    for (int32_t t = n; t < pad64; ++t) {
        px.SetValue((uint32_t)t, 1e30f);
        py.SetValue((uint32_t)t, -1e30f);
    }
    PipeBarrier<PIPE_ALL>();
    // ---- 逐查询（4 条一组打包写回；头尾零头标量写）----
    for (int64_t qi = a.q0; qi < a.q1;) {
        const bool grp = (((qi & 3) == 0) && (qi + 3 < a.q1));
        const int32_t nb = grp ? 4 : 1;
        for (int32_t r = 0; r < nb; ++r) {
            const int64_t qq = qi + r;
            const float qx = qgp[qq * 2];
            const float qy = qgp[qq * 2 + 1];
            const int32_t doff = r * kk;
            int32_t cnt = 0;
            for (int32_t st = 0; st < n && cnt < kk; st += 2048) {
                int32_t lenp = pad64 - st;
                if (lenp > 2048) { lenp = 2048; }
                Adds(dx, px[(uint32_t)st], -qx, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Adds(dy, py[(uint32_t)st], -qy, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Mul(d2, dx, dx, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Mul(dx, dy, dy, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, dx, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, r2, CMPMODE::LE, lenp);
                PipeBarrier<PIPE_V>();
                uint64_t rsv = 0;
                GatherMask(hi, rpj, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)lenp,
                           {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                const int32_t got = (int32_t)rsv;
                if (got > 0) {
                    Adds(hi, hi, st, (uint32_t)got);          // 块内下标 -> 全局 j
                    PipeBarrier<PIPE_V>();
                    for (int32_t t = 0; t < got; ++t) {
                        if (cnt >= kk) { break; }             // 不提前截断：ignSame 不会吃掉名额
                        const int32_t j = hi.GetValue((uint32_t)t);
                        if (a.ignSame && ((int64_t)j == qq)) { continue; }
                        rj.SetValue((uint32_t)(doff + cnt), j);
                        ri.SetValue((uint32_t)(doff + cnt), (int32_t)qq);
                        ++cnt;
                    }
                }
            }
            for (int32_t t = cnt; t < kk; ++t) {
                rj.SetValue((uint32_t)(doff + t), -1);
                ri.SetValue((uint32_t)(doff + t), -1);
            }
        }
        PipeBarrier<PIPE_ALL>();                          // S(标量填行) -> V(Cast)
        if (grp) {
            Cast(o64, rj, RoundMode::CAST_NONE, (uint32_t)(4 * kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO1[(uint32_t)(qi * kk)], o64, {1u, (uint32_t)(4 * kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            Cast(o64, ri, RoundMode::CAST_NONE, (uint32_t)(4 * kk));
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO0[(uint32_t)(qi * kk)], o64, {1u, (uint32_t)(4 * kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        } else {
            RADIUS_ROWSCAL(op1, (int64_t)(qi * kk), rj, 0, kk);
            RADIUS_ROWSCAL(op0, (int64_t)(qi * kk), ri, 0, kk);
        }
        qi += nb;
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}

'''

CALL = """if constexpr (DD == 2 && !FP16) {
        if (RadiusC6UbSort(a)) { return true; }
    }
    """


def main():
    src = io.open(PARENT, encoding='utf-8').read()
    md5 = hashlib.md5(src.encode('utf-8')).hexdigest()
    assert md5 == PARENT_MD5, '父包 md5 变了: %s' % md5
    assert src.count(ANCHOR_CSR) == 1, 'CSR 锚点不唯一'
    assert 'RadiusC6UbSort' not in src, '父包已含新臂'
    tpl = 'template <int DD, bool FP16, class SyncFn>\n'
    assert src.count(tpl + ANCHOR_CSR) == 1, 'CSR 模板头锚点不唯一'
    out = src.replace(tpl + ANCHOR_CSR, ARM_REAL + tpl + ANCHOR_CSR, 1)
    out = out.replace(ANCHOR_CSR + '\n', ANCHOR_CSR + '\n' + CALL, 1)
    assert out.count(ARM_REAL) == 1
    assert 'RadiusC6UbSort(a)' in out
    b = out.encode('utf-8')
    assert b.count(b'\r\n') == 0, 'CRLF 混入'
    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('V2283-ARM OK bytes=%d lines=%d crlf=%d md5=%s' % (
        len(b), out.count('\n') + 1, b.count(b'\r\n'),
        hashlib.md5(b).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
