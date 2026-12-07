# -*- coding: utf-8 -*-
"""v2289-c6-xstrip 的臂生成器（幂等）：查询侧 X 条带分组 + 候选压实 + 早停直扫。

血统：`v2278-c6-rowdirect`（md5 断言）→ 新臂 `RadiusC6XStrip` 插在
`template <int DD, bool FP16, class SyncFn>` **之前**，并在 `RadiusGlobalCSR` 首行挂 `if constexpr`。

唯一变量（相对 T93 `v2283-c6-ubsort`）：**扫描 lane 数**。
  T93 的物理读数把 c6 钉死在「每查询扫 4 个 2048-lane 块 × 8 条向量 op」≈ 3370 cycle；
  本臂把「点集全扫」换成「**只扫 x 落在本桶查询窗内、且按 id 升序压实的候选**」：
    ① 64 点采样估 x 跨度 ⇒ `M = ceil(sqrt(nq))`（c6 的 nq≈102 ⇒ M=11）；
    ② 查询按 x 分桶（计数排序，全标量，≈4 µs）⇒ 同桶查询共用一个窗；
    ③ 窗内候选 = 2 次 `CompareScalar` + 2 次 `GatherMask` + 3 次 `Gather`（**每桶一次**，≈2973 cycle）；
    ④ 窗内候选**保持 id 升序**（`GatherMask` 保序 + 源为 4i 字节 ramp）⇒ first-K 仍是「扫描序前 kk 个」，
       零排序、零归并、零 `SyncAll`、零 GM scatter；
    ⑤ 写回照抄本包已验证的**单行 `Cast`+`DataCopyPad(kk*8)`**（`radius.cpp` L5457 真机跑过，任意 `kk` 都行）。
退化：任一条查询的桶候选 > 2048、或 `nq > 256`、或 x 跨度 ≤ 0 ⇒ 该桶整体走**全扫**（= T93 行为，绝不更慢）。

用法：python -B build\v2289_arm.py
"""
import hashlib
import io
import os
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PARENT = os.path.join(ROOT, 'ops', 'radius', 'v2278-c6-rowdirect', 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'ops', 'radius', 'v2289-c6-xstrip', 'op_kernel', 'radius.cpp')
PARENT_MD5 = '1f7dc1a88d490dcbb7f4cbbad4a6c066'

ANCHOR_CSR = '__aicore__ __attribute__((noinline)) bool RadiusGlobalCSR(const RadiusCoreArgs &a, SyncFn syncAll) {'

ARM_REAL = r'''
// ===== [v2289 · 唯一变量] 查询侧 X 条带分组 + 候选压实 + 早停直扫 =====
//   只扫"x 落在本桶查询窗内"的候选（按 id 升序压实），lane 数从 8192 降到 ~512~1024。
//   UB 峰值 161 024 B（全部基址 32 B 对齐）。
__aicore__ inline bool RadiusC6XStrip(const RadiusCoreArgs &a) {
    if (a.seg || a.bx != 1 || a.by != 1) { return false; }
    if (a.n <= 0 || a.n > 8192) { return false; }
    const int32_t kk = (int32_t)a.k;
    if (kk < 1 || kk > 64) { return false; }
    if (!(a.r > 0.0f)) { return false; }
    if (a.probe) { return false; }
    if (a.q1 <= a.q0) { return true; }
    const int32_t n = (int32_t)a.n;
    const int32_t pad64 = (n + 127) & ~63;                // 恒留 >=64 槽毒尾：哨兵 id = n 必须落在 UB 内的毒区
    const float r2 = a.r2;
    const float rr = a.r;
    // ---- UB（绝对偏移，全部 32 B 对齐；峰值 161 024 B）----
    LocalTensor<float>   px (TPosition::VECCALC, 0,      8256);   // (1)
    LocalTensor<float>   py (TPosition::VECCALC, 33024,  8256);   // (2)
    LocalTensor<int32_t> ix4(TPosition::VECCALC, 66048,  2048);   // 块内 4*i
    LocalTensor<int32_t> cbf(TPosition::VECCALC, 74240,  8192);   // 候选 x=cf[0] y=cf[2048]
    LocalTensor<int32_t> ix8(TPosition::VECCALC, 107008, 512);    // 8*i
    LocalTensor<int32_t> hb (TPosition::VECCALC, 109056, 2048);   // 块内偏移/命中
    LocalTensor<int32_t> hi2(TPosition::VECCALC, 117248, 2176);   // 候选偏移
    LocalTensor<float>   sc (TPosition::VECCALC, 125952, 2048);   // 窗暂存/dx
    LocalTensor<float>   dy (TPosition::VECCALC, 134144, 2048);   // dy
    LocalTensor<float>   d2 (TPosition::VECCALC, 142336, 2048);   // |dx|/d2
    LocalTensor<uint8_t> mk (TPosition::VECCALC, 150528, 2048);   // 掩码
    LocalTensor<int32_t> rj (TPosition::VECCALC, 152576, 256);    // 行 id
    LocalTensor<int32_t> ri (TPosition::VECCALC, 153600, 256);    // 行 i
    LocalTensor<int64_t> o64(TPosition::VECCALC, 154624, 256);    // 落盘
    LocalTensor<float>   qxs(TPosition::VECCALC, 156672, 256);    // 查询 x
    LocalTensor<float>   qys(TPosition::VECCALC, 157696, 256);    // 查询 y
    LocalTensor<int32_t> bkt(TPosition::VECCALC, 158720, 256);    // 桶号
    LocalTensor<int32_t> qrd(TPosition::VECCALC, 159744, 256);    // 桶内序
    LocalTensor<int32_t> cbt(TPosition::VECCALC, 160768, 64);     // 桶计数
    __gm__ float   *xgp = (__gm__ float *)a.x;
    __gm__ float   *qgp = (__gm__ float *)a.y;
    __gm__ int64_t *op0 = (__gm__ int64_t *)a.o0;
    __gm__ int64_t *op1 = (__gm__ int64_t *)a.o1;
    GlobalTensor<float>   gx;
    GlobalTensor<int64_t> gO0;
    GlobalTensor<int64_t> gO1;
    gx.SetGlobalBuffer(xgp);
    gO0.SetGlobalBuffer(op0);
    gO1.SetGlobalBuffer(op1);
    LocalTensor<float> cf = cbf.template ReinterpretCast<float>();   // 候选 x 平面 = cf[0]
    // ---- 两条 index ramp：8 次 SetValue + 倍长 `Adds<int32_t>` ----
    for (int32_t i = 0; i < 8; ++i) {
        ix4.SetValue((uint32_t)i, i * 4);
        ix8.SetValue((uint32_t)i, i * 8);
    }
    PipeBarrier<PIPE_ALL>();
    for (int32_t L = 8; L < 2048; L <<= 1) {
        if (L < 512) { Adds(ix8[L], ix8[0], L * 8, (uint32_t)L); }
        Adds(ix4[L], ix4[0], L * 4, (uint32_t)L);
    }
    PipeBarrier<PIPE_V>();
    // ---- 点 x/y 解交错常驻（1D DataCopy + Gather，真机已验证写法）----
    for (int32_t p = 0; p < n; p += 512) {
        int32_t c = n - p;
        if (c > 512) { c = 512; }
        const int32_t bulk = c & ~7;
        if (bulk > 0) {
            DataCopy(sc, gx[(uint32_t)(p * 2)], (uint32_t)(bulk * 2));
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
            Gather(px[(uint32_t)p], sc, ix8.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)bulk);
            PipeBarrier<PIPE_V>();
            Gather(py[(uint32_t)p], sc, ix8.template ReinterpretCast<uint32_t>(), 4u, (uint32_t)bulk);
            PipeBarrier<PIPE_V>();
        }
        for (int32_t t = bulk; t < c; ++t) {
            px.SetValue((uint32_t)(p + t), xgp[(int64_t)(p + t) * 2]);
            py.SetValue((uint32_t)(p + t), xgp[(int64_t)(p + t) * 2 + 1]);
        }
    }
    for (int32_t t = n; t < pad64; ++t) {                 // pad 到 64 倍数；-1e30 平方必溢出 inf
        px.SetValue((uint32_t)t, -1e30f);
        py.SetValue((uint32_t)t, -1e30f);
    }
    PipeBarrier<PIPE_ALL>();
    // ---- 查询分桶（标量计数排序；M = ceil(sqrt(nq))，c6 的 nq≈102 ⇒ M=11）----
    const int32_t nq = (int32_t)(a.q1 - a.q0);
    int32_t nb = 1;
    float xlo = 0.0f;
    float xsc = 0.0f;
    bool useB = false;
    if (nq <= 256) {
        float mn = 1e30f;
        float mx = -1e30f;
        int32_t stp = n / 64;
        if (stp < 1) { stp = 1; }
        for (int32_t i = 0; i < n; i += stp) {
            const float v = px.GetValue((uint32_t)i);
            if (v < mn) { mn = v; }
            if (v > mx) { mx = v; }
        }
        const float sp = mx - mn;
        if (sp > 0.0f) {
            int32_t m2 = 1;
            while (m2 * m2 < nq) { ++m2; }
            nb = m2 < 2 ? 2 : (m2 > 32 ? 32 : m2);
            xlo = mn;
            xsc = (float)nb / sp;
            useB = true;
        }
    }
    if (useB) {
        for (int32_t i = 0; i < nq; ++i) {
            const int64_t qq = a.q0 + i;
            qxs.SetValue((uint32_t)i, qgp[qq * 2]);
            qys.SetValue((uint32_t)i, qgp[qq * 2 + 1]);
        }
        for (int32_t b = 0; b < nb; ++b) { cbt.SetValue((uint32_t)b, 0); }
        for (int32_t i = 0; i < nq; ++i) {
            int32_t b = (int32_t)((qxs.GetValue((uint32_t)i) - xlo) * xsc);
            b = b < 0 ? 0 : (b >= nb ? nb - 1 : b);
            bkt.SetValue((uint32_t)i, b);
            cbt.SetValue((uint32_t)b, cbt.GetValue((uint32_t)b) + 1);
        }
        int32_t acc = 0;
        for (int32_t b = 0; b < nb; ++b) {
            const int32_t c = cbt.GetValue((uint32_t)b);
            cbt.SetValue((uint32_t)b, acc);
            acc += c;
        }
        for (int32_t i = 0; i < nq; ++i) {
            const int32_t b = bkt.GetValue((uint32_t)i);
            const int32_t p2 = cbt.GetValue((uint32_t)b);
            qrd.SetValue((uint32_t)p2, i);
            cbt.SetValue((uint32_t)b, p2 + 1);
        }
        PipeBarrier<PIPE_ALL>();
    }
    // ---- 逐桶：建窗一次，桶内逐查询扫窗 ----
    int32_t qf = 0;
    for (int32_t b = 0; b < nb; ++b) {
        int32_t gn = nq;
        int32_t q0 = 0;
        if (useB) {
            const int32_t cb = cbt.GetValue((uint32_t)b) - (b > 0 ? cbt.GetValue((uint32_t)(b - 1)) : 0);
            q0 = qf;
            gn = (b == nb - 1) ? (nq - qf) : cb;
            qf += gn;
        }
        float bmn = 0.0f;
        float bmx = 0.0f;
        if (useB) {
            for (int32_t t = 0; t < gn; ++t) {
                const int32_t i2 = qrd.GetValue((uint32_t)(q0 + t));
                const float v = qxs.GetValue((uint32_t)i2);
                if (t == 0 || v < bmn) { bmn = v; }
                if (t == 0 || v > bmx) { bmx = v; }
            }
        }
        bool cand = false;
        int32_t span = pad64;
        if (useB && gn > 0) {
            // 单趟窗测试：|px - mid| <= wid  <=>  bmn-r <= px <= bmx+r（Adds 负数 + Abs，一次掩码）
            const float lo = bmn - rr;
            const float up = bmx + rr;
            const float mid = 0.5f * (lo + up);
            const float wid = 0.5f * (up - lo);
            int32_t ap = 0;                                   // 8 对齐追加位置
            bool ovf = false;
            for (int32_t pb = 0; pb < pad64; pb += 2048) {
                int32_t bl = pad64 - pb;
                if (bl > 2048) { bl = 2048; }
                Adds(sc, px[(uint32_t)pb], -mid, (uint32_t)bl);
                PipeBarrier<PIPE_V>();
                Abs(d2, sc, (uint32_t)bl);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, wid, CMPMODE::LE, (uint32_t)bl);
                PipeBarrier<PIPE_V>();
                uint64_t rv = 0;
                GatherMask(hb, ix4, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)bl,
                           {1, 1, 0, 0}, rv);
                PipeBarrier<PIPE_V>();
                const int32_t cn = (int32_t)rv;
                const int32_t cn8 = (cn + 7) & ~7;
                if (ap + cn8 > 2048) { ovf = true; break; }   // 窗超 2048 ⇒ 整桶退回全扫
                if (cn > 0) {
                    Adds(hb, hb, pb * 4, (uint32_t)cn);       // 块内 -> 全局字节偏移
                    PipeBarrier<PIPE_V>();
                }
                for (int32_t t = cn; t < cn8; ++t) { hb.SetValue((uint32_t)t, n * 4); }  // 哨兵=点 n（毒）
                if (cn8 > 0) {
                    PipeBarrier<PIPE_ALL>();
                    DataCopy(hi2[(uint32_t)ap], hb, (uint32_t)cn8);
                    PipeBarrier<PIPE_ALL>();
                }
                ap += cn8;
                if (cn8 == 0) { continue; }
            }
            if (!ovf) {
                int32_t lp = (ap + 63) & ~63;
                if (ap > 0) {
                    Gather(cf[0], px, hi2.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)ap);
                    PipeBarrier<PIPE_V>();
                    Gather(cf[2048], py, hi2.template ReinterpretCast<uint32_t>(), 0u, (uint32_t)ap);
                    PipeBarrier<PIPE_V>();
                } else {
                    lp = 64;
                }
                for (int32_t t = ap; t < lp; ++t) {
                    cf.SetValue((uint32_t)t, -1e30f);
                    cf.SetValue((uint32_t)(2048 + t), -1e30f);
                }
                PipeBarrier<PIPE_ALL>();
                span = lp;
                cand = true;
            }
        }
        if (!cand) { span = pad64; }
        for (int32_t g2 = 0; g2 < gn; ++g2) {
            const int32_t i2 = useB ? qrd.GetValue((uint32_t)(q0 + g2)) : g2;
            const int64_t qq = a.q0 + i2;
            float qx = qgp[qq * 2];
            float qy = qgp[qq * 2 + 1];
            if (useB) {
                qx = qxs.GetValue((uint32_t)i2);
                qy = qys.GetValue((uint32_t)i2);
            }
            LocalTensor<float> sx = px;
            LocalTensor<float> sy = py;
            LocalTensor<int32_t> gs = ix4;
            int32_t b4 = 4;
            if (cand) { sx = cf[0]; sy = cf[2048]; gs = hi2; b4 = 0; }
            int32_t cnt = 0;
            for (int32_t st = 0; st < span && cnt < kk; st += 2048) {
                int32_t lenp = span - st;
                if (lenp > 2048) { lenp = 2048; }
                Adds(sc, sx[(uint32_t)st], -qx, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Adds(dy, sy[(uint32_t)st], -qy, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Mul(d2, sc, sc, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Mul(sc, dy, dy, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                Add(d2, d2, sc, (uint32_t)lenp);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, d2, r2, CMPMODE::LE, lenp);
                PipeBarrier<PIPE_V>();
                uint64_t rsv = 0;
                GatherMask(hb, gs, mk.template ReinterpretCast<uint32_t>(), true, (uint32_t)lenp,
                           {1, 1, 0, 0}, rsv);
                PipeBarrier<PIPE_V>();
                const int32_t got = (int32_t)rsv;
                if (got > 0) {
                    if (b4 != 0) {
                        Adds(hb, hb, b4 * st, (uint32_t)got);
                        PipeBarrier<PIPE_V>();
                    }
                    for (int32_t t = 0; t < got; ++t) {
                        if (cnt >= kk) { break; }
                        const int32_t j = hb.GetValue((uint32_t)t) / 4;
                        if (a.ignSame && ((int64_t)j == qq)) { continue; }
                        rj.SetValue((uint32_t)cnt, j);
                        ri.SetValue((uint32_t)cnt, (int32_t)qq);
                        ++cnt;
                    }
                }
            }
            for (int32_t t = cnt; t < kk; ++t) {
                rj.SetValue((uint32_t)t, -1);
                ri.SetValue((uint32_t)t, -1);
            }
            PipeBarrier<PIPE_ALL>();
            Cast(o64, rj, RoundMode::CAST_NONE, (uint32_t)kk);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO1[(uint32_t)(qq * kk)], o64, {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            Cast(o64, ri, RoundMode::CAST_NONE, (uint32_t)kk);
            PipeBarrier<PIPE_V>();
            SetFlag<HardEvent::V_MTE3>(0);
            WaitFlag<HardEvent::V_MTE3>(0);
            DataCopyPad(gO0[(uint32_t)(qq * kk)], o64, {1u, (uint32_t)(kk * 8), 0u, 0u, 0u});
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
        }
    }
    PipeBarrier<PIPE_ALL>();
    return true;
}

'''

CALL = """if constexpr (DD == 2 && !FP16) {
        if (RadiusC6XStrip(a)) { return true; }
    }
    """


def main():
    src = io.open(PARENT, encoding='utf-8').read()
    md5 = hashlib.md5(src.encode('utf-8')).hexdigest()
    assert md5 == PARENT_MD5, '父包 md5 变了: %s' % md5
    assert src.count(ANCHOR_CSR) == 1, 'CSR 锚点不唯一'
    assert 'RadiusC6XStrip' not in src, '父包已含新臂'
    tpl = 'template <int DD, bool FP16, class SyncFn>\n'
    assert src.count(tpl + ANCHOR_CSR) == 1, 'CSR 模板头锚点不唯一'
    out = src.replace(tpl + ANCHOR_CSR, ARM_REAL + tpl + ANCHOR_CSR, 1)
    out = out.replace(ANCHOR_CSR + '\n', ANCHOR_CSR + '\n' + CALL, 1)
    assert out.count(ARM_REAL) == 1
    assert 'RadiusC6XStrip(a)' in out
    b = out.encode('utf-8')
    assert b.count(b'\r\n') == 0, 'CRLF 混入'
    with io.open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    print('V2289-ARM OK bytes=%d lines=%d crlf=%d md5=%s' % (
        len(b), out.count('\n') + 1, b.count(b'\r\n'),
        hashlib.md5(b).hexdigest()))
    return 0


if __name__ == '__main__':
    sys.exit(main())
