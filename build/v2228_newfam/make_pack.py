# -*- coding: utf-8 -*-
"""生成 ops/radius/v2228-c6-newfam/：v2221-s4pack-c4dma 整目录复制 + 只加一个 noinline 新臂 + 一行调用点。
严禁改冻结区；只写新包。CRLF 一律 0。"""
import io
import os
import shutil
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2228-c6-newfam')

FUNC = r'''
// ============ [v2228 · 唯一变量] c6 专属「X 四分桶 + 连续窗口」臂：零 SyncAll / 零 GM scratch / 全 UB 副本 ============
//   与 `RadiusGlobalCSR` 的结构差别：每核**独占全部 n 点**并自建桶表，不做任何跨核交换 ⇒ 零 barrier、零 scratch，
//   `workspace[0]` 保持 0。桶 = x 的二分划分（`GatherMask` 稳定压实 ⇒ 桶内保持 j 升序）；查询窗口 = 桶区间
//   [b0,b1] 在池里的**一段连续区**，故 first-K 仍按 j 升序（跨桶时按行内插入排序收口）。
//   桶界只由 8 个采样点的 min/max 定，**只影响平衡、不影响正确性**：任意单调桶界 + 两端钳位下，
//   [qx-r, qx+r] 必被 [of[b0], of[b1+1]) 覆盖，且越界车道必是 x > qx+r（由精确 d2<=r2 复核排除）。
template <int DD, bool FP16, class SyncFn>
__aicore__ __attribute__((noinline)) bool RadiusC6XWin(const RadiusCoreArgs &a, SyncFn sync) {
    if constexpr (DD != 2 || FP16) { return false; } else {
    (void)sync;
    if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { return false; }
    if (((reinterpret_cast<uint64_t>(a.o0) & 63u) != 0u) ||
        ((reinterpret_cast<uint64_t>(a.o1) & 63u) != 0u)) { return false; }
    if (a.seg || a.bx != 1 || a.by != 1 || a.ignSame || a.probe) { return false; }
    if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { return false; }
    const int64_t n = a.n, kk = a.k, mm = a.m;
    if (n < 2048 || n > 8192 || (n & 7) != 0) { return false; }
    if (kk < 9 || kk > 31) { return false; }
    if (mm < 1024 || mm > 32768) { return false; }
    const int64_t bnv = a.bn, bidv = a.bid;
    if (bnv != 40 || bidv < 0 || bidv >= bnv) { return false; }
    const int64_t qa = mm * bidv / bnv;                  // 全局等分，与核号无关 ⇒ 40 核一致
    const int64_t qb = mm * (bidv + 1) / bnv;
    if ((qa & 3) != 0 || ((qb - qa) & 3) != 0) { return false; }   // 组写回 4 查询对齐（64 B）
    const int64_t nq = qb - qa;
    if (nq == 0) { return true; }

    const int32_t n32 = (int32_t)n;
    const int32_t k32 = (int32_t)kk;
    const int32_t capP = 8192 + 64;
    const int32_t uSY = 0, uS0X = 32768, uS0J = 65664, uP1X = 98560, uP1J = 131456;
    const int32_t uRAW = 164352, uIXC = 172544, uMK = 176640, uEnd = 177664;
    static_assert(uEnd <= 188928, "v2228 UB budget violated");
    const int32_t uT0 = uP1X, uT1 = uP1X + 8192, uPOS = uP1J, uQB = uP1J + 8192;
    const int32_t uRI = uQB + 1024, uRJ = uRI + 1024, uP64A = uRJ + 1024, uP64B = uP64A + 2048;
    static_assert(uP64B + 2048 <= 164352, "v2228 work budget violated");

    LocalTensor<float>   sy  (TPosition::VECCALC, (uint32_t)uSY,  (uint32_t)n32);
    LocalTensor<float>   s0x (TPosition::VECCALC, (uint32_t)uS0X, (uint32_t)capP);
    LocalTensor<int32_t> s0j (TPosition::VECCALC, (uint32_t)uS0J, (uint32_t)capP);
    LocalTensor<float>   p1x (TPosition::VECCALC, (uint32_t)uP1X, (uint32_t)capP);
    LocalTensor<int32_t> p1j (TPosition::VECCALC, (uint32_t)uP1J, (uint32_t)capP);
    LocalTensor<float>   raw (TPosition::VECCALC, (uint32_t)uRAW, 2048u);
    LocalTensor<int32_t> ixc (TPosition::VECCALC, (uint32_t)uIXC, 1024u);
    LocalTensor<uint32_t> ixcU = ixc.template ReinterpretCast<uint32_t>();
    LocalTensor<uint8_t> mk  (TPosition::VECCALC, (uint32_t)uMK, 1024u);
    LocalTensor<uint32_t> mkw = mk.template ReinterpretCast<uint32_t>();
    LocalTensor<float>   t0  (TPosition::VECCALC, (uint32_t)uT0, 2048u);
    LocalTensor<float>   t1  (TPosition::VECCALC, (uint32_t)uT1, 2048u);
    LocalTensor<int32_t> pos (TPosition::VECCALC, (uint32_t)uPOS, 2048u);
    LocalTensor<float>   qbf (TPosition::VECCALC, (uint32_t)uQB, 64u);
    LocalTensor<int32_t> ri  (TPosition::VECCALC, (uint32_t)uRI, 256u);
    LocalTensor<int32_t> rj  (TPosition::VECCALC, (uint32_t)uRJ, 256u);
    LocalTensor<int64_t> p64a(TPosition::VECCALC, (uint32_t)uP64A, 256u);
    LocalTensor<int64_t> p64b(TPosition::VECCALC, (uint32_t)uP64B, 256u);

    // ---- 载入：交错 (x,y) → 平面 x + 平面 y；池下标 j4 = 4*j（packed y 的字节偏移）----
    { for (int32_t i = 0; i < 8; ++i) { ixc.SetValue((uint32_t)i, i * 8); } }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < 1024u; sp <<= 1) {
        const uint32_t cn = ((1024u - sp) < sp) ? (1024u - sp) : sp;
        Adds(ixc[(int32_t)sp], ixc, (int32_t)(sp * 8), (int32_t)((cn + 7u) & ~7u));
        PipeBarrier<PIPE_V>();
    }
    { for (int32_t i = 0; i < 8; ++i) { s0j.SetValue((uint32_t)i, i * 4); } }
    PipeBarrier<PIPE_ALL>();
    for (uint32_t sp = 8u; sp < (uint32_t)n32; sp <<= 1) {
        const uint32_t cn = (((uint32_t)n32 - sp) < sp) ? ((uint32_t)n32 - sp) : sp;
        Adds(s0j[(int32_t)sp], s0j, (int32_t)(sp * 4), (int32_t)((cn + 7u) & ~7u));
        PipeBarrier<PIPE_V>();
    }
    for (int64_t base = 0; base < n; base += 1024) {
        const int32_t ln = (int32_t)(((n - base) < 1024) ? (n - base) : 1024);
        const int32_t al = (ln + 7) & ~7;
        GlobalTensor<float> gp;
        gp.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x) + base * 2);
        DataCopyPad(raw, gp, {1, (uint32_t)(ln * 8), 0, 0, 0}, {false, 0, 0, 0});
        SetFlag<HardEvent::MTE2_V>(0);
        WaitFlag<HardEvent::MTE2_V>(0);
        Gather(s0x[(int32_t)base], raw, ixcU, 0u, (uint32_t)al);
        PipeBarrier<PIPE_ALL>();
        Gather(sy[(int32_t)base], raw, ixcU, 4u, (uint32_t)al);
        PipeBarrier<PIPE_ALL>();
        SetFlag<HardEvent::V_MTE2>(0);
        WaitFlag<HardEvent::V_MTE2>(0);
    }

    // ---- 桶界：8 点采样 min/max（只影响平衡）----
    __gm__ float *gpf = reinterpret_cast<__gm__ float *>(a.x);
    float xs0 = gpf[0], xs1 = gpf[0];
    { const int64_t st = (n > 16) ? (n >> 3) : 1;
      for (int32_t t = 1; t < 8; ++t) {
        const float v = gpf[(st * t) * 2];
        if (v < xs0) { xs0 = v; }
        if (v > xs1) { xs1 = v; }
      } }
    const float c1 = 0.5f * (xs0 + xs1);
    const float c2 = 0.5f * (xs0 + c1);
    const float c3 = 0.5f * (c1 + xs1);

    // ---- level 0：按 c1 二分 p1（先铺 1e30 哨兵，供对界车道与池内空洞使用）----
    int32_t of[5];
    of[0] = 0; of[1] = 0; of[2] = 0; of[3] = 0; of[4] = 0;
    Duplicate(p1x, 1.0e30f, (uint32_t)capP);
    PipeBarrier<PIPE_V>();
    uint64_t sc = 0;
    CompareScalar(mk, s0x, c1, CMPMODE::LT, n32);
    PipeBarrier<PIPE_ALL>();
    GatherMask(p1x, s0x, mkw, true, (uint32_t)n32, {1, 1, 0, 0}, sc);
    PipeBarrier<PIPE_ALL>();
    const int32_t cA = (int32_t)sc;
    GatherMask(p1j, s0j, mkw, true, (uint32_t)n32, {1, 1, 0, 0}, sc);
    PipeBarrier<PIPE_ALL>();
    const int32_t hb = (cA + 7) & ~7;
    CompareScalar(mk, s0x, c1, CMPMODE::GE, n32);
    PipeBarrier<PIPE_ALL>();
    GatherMask(p1x[hb], s0x, mkw, true, (uint32_t)n32, {1, 1, 0, 0}, sc);
    PipeBarrier<PIPE_ALL>();
    GatherMask(p1j[hb], s0j, mkw, true, (uint32_t)n32, {1, 1, 0, 0}, sc);
    PipeBarrier<PIPE_ALL>();

    // ---- level 1：两段各自二分 → 最终池（s0x/s0j），桶界 of[0..4] ----
    Duplicate(s0x, 1.0e30f, (uint32_t)capP);
    PipeBarrier<PIPE_V>();
    {
        int32_t dcur = 0;
        for (int32_t sg = 0; sg < 2; ++sg) {
            const int32_t sb = (sg == 0) ? 0 : hb;
            const int32_t sl = (sg == 0) ? cA : (n32 - cA);
            const float   cut = (sg == 0) ? c2 : c3;
            of[2 * sg] = dcur;
            if (sl <= 0) { of[2 * sg + 1] = dcur; continue; }
            const int32_t al = (sl + 7) & ~7;
            CompareScalar(mk, p1x[sb], cut, CMPMODE::LT, al);
            PipeBarrier<PIPE_ALL>();
            GatherMask(s0x[dcur], p1x[sb], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sc);
            PipeBarrier<PIPE_ALL>();
            const int32_t cl = (int32_t)sc;
            GatherMask(s0j[dcur], p1j[sb], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sc);
            PipeBarrier<PIPE_ALL>();
            dcur += (cl + 7) & ~7;
            of[2 * sg + 1] = dcur;
            const int32_t ch = sl - cl;
            if (ch > 0) {
                CompareScalar(mk, p1x[sb], cut, CMPMODE::GE, al);
                PipeBarrier<PIPE_ALL>();
                GatherMask(s0x[dcur], p1x[sb], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sc);
                PipeBarrier<PIPE_ALL>();
                GatherMask(s0j[dcur], p1j[sb], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sc);
                PipeBarrier<PIPE_ALL>();
            }
            dcur += (ch + 7) & ~7;
        }
        of[4] = dcur;
    }
    const float span = xs1 - xs0;
    float inv = 0.0f;
    if (span > 0.0f) { inv = 4.0f / span; }

    // ---- 查询：窗口 = 池上连续段 [of[b0], of[b1+1])，每 2048 lane 一块，9 个向量算子/块 ----
    const float rv = a.r;
    const float r2v = a.r2;
    for (int64_t g = qa; g < qb; g += 8) {
        const int32_t gn = (int32_t)(((qb - g) < 8) ? (qb - g) : 8);
        const int32_t gtot = gn * k32;
        Duplicate(ri, (int32_t)-1, (uint32_t)gtot);
        PipeBarrier<PIPE_V>();
        Duplicate(rj, (int32_t)-1, (uint32_t)gtot);
        PipeBarrier<PIPE_ALL>();
        {
            GlobalTensor<float> gq;
            gq.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.x) + g * 2);
            DataCopyPad(qbf, gq, {1, (uint32_t)(gn * 8), 0, 0, 0}, {false, 0, 0, 0});
            SetFlag<HardEvent::MTE2_V>(0);
            WaitFlag<HardEvent::MTE2_V>(0);
        }
        for (int32_t t = 0; t < gn; ++t) {
            const int64_t qi = g + t;
            const float qx = qbf.GetValue((uint32_t)(2 * t));
            const float qy = qbf.GetValue((uint32_t)(2 * t + 1));
            int32_t b0 = 0, b1 = 3;
            if (inv > 0.0f) {
                const float fl = (qx - rv - xs0) * inv;
                const float fh = (qx + rv - xs0) * inv;
                if (fl <= 0.0f) { b0 = 0; } else if (fl >= 3.0f) { b0 = 3; } else { b0 = (int32_t)fl; }
                if (fh <= 0.0f) { b1 = 0; } else if (fh >= 3.0f) { b1 = 3; } else { b1 = (int32_t)fh; }
                if (b1 < b0) { b1 = b0; }
            }
            const int32_t lo = of[b0], hi = of[b1 + 1];
            const uint32_t ro = (uint32_t)t * (uint32_t)k32;
            int32_t h = 0;
            for (int32_t bs = lo; bs < hi; bs += 2048) {
                const int32_t ln = ((hi - bs) < 2048) ? (hi - bs) : 2048;
                const int32_t al = (ln + 7) & ~7;
                Gather(t0, sy, s0j[bs].template ReinterpretCast<uint32_t>(), 0u, (uint32_t)al);
                PipeBarrier<PIPE_ALL>();
                Adds(t0, t0, -qy, (int32_t)al);
                PipeBarrier<PIPE_V>();
                Mul(t0, t0, t0, (int32_t)al);
                PipeBarrier<PIPE_V>();
                Adds(t1, s0x[bs], -qx, (int32_t)al);
                PipeBarrier<PIPE_V>();
                Mul(t1, t1, t1, (int32_t)al);
                PipeBarrier<PIPE_V>();
                Add(t1, t1, t0, (int32_t)al);
                PipeBarrier<PIPE_V>();
                CompareScalar(mk, t1, r2v, CMPMODE::LE, (int32_t)al);
                PipeBarrier<PIPE_ALL>();
                uint64_t sel = 0;
                GatherMask(pos, s0j[bs], mkw, true, (uint32_t)al, {1, 1, 0, 0}, sel);
                PipeBarrier<PIPE_ALL>();
                const int32_t nh = (int32_t)sel;
                for (int32_t u = 0; u < nh; ++u) {
                    const int32_t jv = (int32_t)(pos.GetValue((uint32_t)u) >> 2);
                    if (jv < 0 || (int64_t)jv >= n) { continue; }
                    bool ins = (h < k32);
                    if (!ins) { ins = (jv < rj.GetValue(ro + (uint32_t)(k32 - 1))); }
                    if (!ins) { continue; }
                    int32_t p = (h < k32) ? h : (k32 - 1);
                    while (p > 0) {
                        const int32_t pv = rj.GetValue(ro + (uint32_t)(p - 1));
                        if (pv <= jv) { break; }
                        rj.SetValue(ro + (uint32_t)p, pv);
                        ri.SetValue(ro + (uint32_t)p, ri.GetValue(ro + (uint32_t)(p - 1)));
                        --p;
                    }
                    rj.SetValue(ro + (uint32_t)p, jv);
                    ri.SetValue(ro + (uint32_t)p, (int32_t)qi);
                    if (h < k32) { ++h; }
                }
            }
        }
        // 组写回：Cast(int64) + 一次 DataCopyPad（组基址 4 查询对齐 ⇒ 64 B）
        PipeBarrier<PIPE_ALL>();
        Cast(p64a, ri, RoundMode::CAST_NONE, (int32_t)gtot);
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::V_MTE3>(0);
        WaitFlag<HardEvent::V_MTE3>(0);
        {
            GlobalTensor<int64_t> g0;
            g0.SetGlobalBuffer(a.o0);
            DataCopyPad(g0[(uint32_t)(g * kk)], p64a, {1, (uint32_t)(gtot * 8), 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
        PipeBarrier<PIPE_ALL>();
        Cast(p64b, rj, RoundMode::CAST_NONE, (int32_t)gtot);
        PipeBarrier<PIPE_V>();
        SetFlag<HardEvent::V_MTE3>(0);
        WaitFlag<HardEvent::V_MTE3>(0);
        {
            GlobalTensor<int64_t> g1;
            g1.SetGlobalBuffer(a.o1);
            DataCopyPad(g1[(uint32_t)(g * kk)], p64b, {1, (uint32_t)(gtot * 8), 0, 0, 0});
        }
        SetFlag<HardEvent::MTE3_V>(0);
        WaitFlag<HardEvent::MTE3_V>(0);
        PipeBarrier<PIPE_ALL>();
    }
    return true;
    }
}
'''

CALL_OLD = """                if (td_.d == 2u) {
                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
"""
CALL_NEW = """                if (td_.d == 2u) {
                    if (RadiusC6XWin<2, false>(args_, DevSyncAll{})) { return; }
                    if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
"""


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if not os.path.isdir(SRC):
        print('MISSING base %s' % SRC)
        return 1
    if os.path.isdir(DST):
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    print('copied %s -> %s' % (SRC, DST))

    kp = os.path.join(DST, 'op_kernel', 'radius.cpp')
    t = io.open(kp, encoding='utf-8', newline='').read()
    assert t.count('\r\n') == 0, 'base has CRLF'
    assert 'RadiusC6XWin' not in t
    banner = '// ============ [v2023] `RadiusGlobalCSR`'
    assert t.count(banner) == 1, t.count(banner)
    i = t.find(banner)
    t = t[:i] + FUNC.strip('\n') + '\n\n' + t[i:]
    assert t.count(CALL_OLD) == 1, t.count(CALL_OLD)
    t = t.replace(CALL_OLD, CALL_NEW)
    assert '\r' not in t
    io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
    print('patched kernel: +%d chars, total chars=%d' % (len(FUNC), len(t)))

    tot = 0
    for rel in ['op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
                'op_host/radius.cpp', 'op_kernel/radius.cpp']:
        p = os.path.join(DST, rel)
        b = io.open(p, 'rb').read()
        tot += len(b)
        print('  %-30s %7d B  CRLF=%d' % (rel, len(b), b.count(b'\r\n')))
    print('4 文件合计 = %d B （红线 < 390000）%s' % (tot, 'OK' if tot < 390000 else 'FAIL'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
