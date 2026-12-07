# -*- coding: utf-8 -*-
# =====================================================================
# [v2231-us4-d3gmask] —— `D=3` 解交错换机身：3 字周期掩码 + `GatherMask`
#   母包 = v2230-us4-psync（= v2221 + 两处屏障精确化，双门 34/34）
#   唯一变量 = `DD == 3` 的解交错机制（不改门、不改 cap、不改 `B`）
#
# 现状（v2221/v2230 的 `else` 支）：
#   `ix` 字节下标表（8 轮倍长 `Adds` 造 0/12/24… 的表）+ 3 次 `Gather(c0,c1,c2, raw, ix, 0/4/8, nvu)`
#   ⇒ 每条查询每 lane 一次"索引搜集"，实测 prep 里 3× Gather = 0.888 µs（造表 0.132 是 `ixf`，
#     与本改动无关，保留）。
#
# 换法（周期 3 的通道掩码）：
#   word `w` 的 bit `i` 命中源 lane `L = 32w + i` 当且仅当 `L % 3 == c`（c=0/1/2 → x/y/z）。
#   w=0：bit 0,3,6,… ⇒ 0x49249249；w=1（lane 32..63，32≡2 mod 3）⇒ 0x92492492；w=2 ⇒ 0x24924924；
#   三个 uint32 = 96 lane = **32 个 3D 点 = 一整个周期**，之后逐字循环。
#   y 通道 = 同一周期序列整体**位移一个 word**（起点 0x92492492），z 再位移一个（起点 0x24924924）。
#   ⇒ 三份掩码都是"起点不同、周期相同"，各自 3 个字 + 倍长 `Adds` 铺满 `ceil(3n/32)` 字即可
#     （n=448 ⇒ 42 字；n=2048 ⇒ 192 字），成本 ≈ 9 次标量 `SetValue` + 21 次 ≤192 字的 `Adds`
#     ≈ 0.02~0.05 µs，替掉 0.888 µs 的 3 次 `Gather`。
#
#   然后 `GatherMask`（**与 `DD == 2` 支逐字同形的调用**，只是掩码 tensor 换成周期 3 的）：
#     输出长度 = 掩码在 `3*nvu` lane 上的 popcount = `nvu` ⇒ 恰好覆盖 `[0, nvu)`，
#     毒尾 `[nvu, al)` 在之后按 `DD == 2` 支同法补（那段里原有的 `PIPE_ALL` 已在 v2230 换成 `S_V`）。
#   掩码越界位：`GatherMask` 只处理 `mask = 3*nvu` 个 lane，末字多出来的高位**不被检查** ⇒ 无需截断。
#   掩码缓冲：`oIX` 是 8 KB = 2048 字（原 `ix` 表用），三份掩码最多 3×192+30 = 606 字 ⇒ 安全；
#     每份起点间距 `spw` 取 8 字的整数倍 ⇒ **32 B 对齐**（UB 写粒度）。
# =====================================================================
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2230-us4-psync')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2231-us4-d3gmask')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']

# ① 删掉为 `Gather` 服务的字节下标表倍长（8 轮、最长到 nvu 字）——`Gather` 没了，表就没人读。
H1_OLD = """        if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }
        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);"""
H1_NEW = """        // [v2231] `DD == 3` 的 `Gather` 字节下标表已随 `Gather` 一起退役：这里只剩 `ixf` 倍长。
        Adds(ixf[sp], ixf, (float)(int32_t)sp,    c8);"""

# ② `DD == 3` 解交错换机身
H2_OLD = """    } else {
        const uint32_t pf  = (nvu / 64u) * 64u;
        const uint32_t pfl = al - pf;
        if (pfl > 0u) {
            Duplicate(c0[pf], GRID_FAR, pfl);
            Duplicate(c1[pf], GRID_FAR, pfl);
            if (DD == 3) { Duplicate(c2[pf], GRID_FAR, pfl); }
            PipeBarrier<PIPE_V>();
        }
        Gather(c0, raw, ix, 0u, nvu);
        Gather(c1, raw, ix, 4u, nvu);
        if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
        PipeBarrier<PIPE_V>();
    }"""
H2_NEW = """    } else {
        //   ===== [v2231 · 唯一变量] `D=3` 解交错：3 字周期掩码 + `GatherMask`（零 `ix` 表、零 `Gather`）=====
        //   word `w` 的 bit `i` ⇒ 源 lane `L = 32w + i`；命中条件 `L % 3 == c`。
        //   三个字 = 96 lane = 32 个 3D 点 = 一整个周期：x=0x49249249 / y=0x92492492 / z=0x24924924；
        //   y、z 只是同一周期序列**起点位移一/两个字**（等价于"整串循环右移 1/2 字"）。
        const uint32_t nw3 = (nvu * 3u + 31u) / 32u;             // 覆盖 `3*nvu` lane 的字数（<=192）
        const uint32_t spw = ((nw3 + 7u) & ~7u) + 8u;            // 每通道起点间距：8 字整数倍 ⇒ 32 B 对齐
        LocalTensor<int32_t> mka = ixs;                          // oIX + 0
        LocalTensor<int32_t> mkb = ixs[spw];                     // oIX + spw*4 B
        LocalTensor<int32_t> mkc = ixs[2u * spw];
        //   3 字基 + 倍长铺满：块长恒为 3 的倍数 ⇒ 周期逐字保持；
        //   `Adds` 的 8 字圆整会在前沿之外多写几个字（与 `ixf` 那道倍长完全同构），
        //   而那些字永远落在下一轮的前沿之后、被下一轮整段覆写 ⇒ 不会被当数据读。
        mka.SetValue(0u, (int32_t)0x49249249); mka.SetValue(1u, (int32_t)0x92492492); mka.SetValue(2u, (int32_t)0x24924924);
        mkb.SetValue(0u, (int32_t)0x92492492); mkb.SetValue(1u, (int32_t)0x24924924); mkb.SetValue(2u, (int32_t)0x49249249);
        mkc.SetValue(0u, (int32_t)0x24924924); mkc.SetValue(1u, (int32_t)0x49249249); mkc.SetValue(2u, (int32_t)0x92492492);
        SetFlag<HardEvent::S_V>(0);                               // S(SetValue 三字基) → V(下面倍长)
        WaitFlag<HardEvent::S_V>(0);
        for (uint32_t cnt = 3u; cnt < nw3; cnt <<= 1) {
            const uint32_t urem = nw3 - cnt;
            const uint32_t ncp  = (urem < cnt) ? urem : cnt;
            const int32_t  c8m  = (int32_t)((ncp + 7u) & ~7u);
            Adds(mka[cnt], mka, 0, c8m);
            Adds(mkb[cnt], mkb, 0, c8m);
            Adds(mkc[cnt], mkc, 0, c8m);
            PipeBarrier<PIPE_V>();
        }
        const uint32_t nacnt = nvu * 3u;
        LocalTensor<int32_t> rawI2 = raw.template ReinterpretCast<int32_t>();
        uint64_t rsv3 = 0;
        GatherMask(c0.template ReinterpretCast<int32_t>(), rawI2,
                   mka.template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv3);
        PipeBarrier<PIPE_V>();
        GatherMask(c1.template ReinterpretCast<int32_t>(), rawI2,
                   mkb.template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv3);
        PipeBarrier<PIPE_V>();
        GatherMask(c2.template ReinterpretCast<int32_t>(), rawI2,
                   mkc.template ReinterpretCast<uint32_t>(), true, nacnt, {1, 1, 0, 0}, rsv3);
        PipeBarrier<PIPE_V>();
        //   毒尾 `[nvu, al)`：`GatherMask` 只写 `[0, nvu)`（= popcount），与 `DD == 2` 支同法补。
        const uint32_t nvu8 = (uint32_t)((nvu + 7u) & ~7u);
        if (nvu < al) {
            for (uint32_t e = nvu; e < nvu8; ++e) {
                c0.SetValue(e, GRID_FAR);
                c1.SetValue(e, GRID_FAR);
                c2.SetValue(e, GRID_FAR);
            }
            SetFlag<HardEvent::S_V>(0);                           // S(标量投毒) → V(下面 Duplicate)
            WaitFlag<HardEvent::S_V>(0);
            if (nvu8 < al) {
                Duplicate(c0[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                Duplicate(c1[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
                Duplicate(c2[nvu8], GRID_FAR, (uint32_t)(al - nvu8));
            }
            PipeBarrier<PIPE_V>();
        }
    }"""


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub1(t, old, new, tag):
    c = t.count(old)
    if c != 1:
        raise SystemExit('[FATAL] %s 锚点命中 %d 次（要求 1）' % (tag, c))
    return t.replace(old, new, 1)


def main():
    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
        wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))
    k = rd(os.path.join(SRC, FILES[0]))
    k = sub1(k, H1_OLD, H1_NEW, 'H1')
    k = sub1(k, H2_OLD, H2_NEW, 'H2')
    wr(os.path.join(DST, FILES[0]), k)

    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        tot += len(s.encode('utf-8'))
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), len(s.encode('utf-8')),
                                       hashlib.md5(s.encode('utf-8')).hexdigest()))
    print('total %d B (limit 390000)' % tot)
    print('CRLF=%d  Gather(=%d  GatherMask(=%d  PIPE_ALL=%d  PIPE_ALL@µs=%d'
          % (k.count('\r\n'),
             len([1 for i, ln in enumerate(k.split('\n'), 1) if 'Gather(' in ln and 2280 <= i <= 2900]),
             k.count('GatherMask('), k.count('PipeBarrier<PIPE_ALL>'),
             sum(1 for i, ln in enumerate(k.split('\n'), 1)
                 if 'PipeBarrier<PIPE_ALL>' in ln and 2280 <= i <= 2900)))
    for tok in ('PRINTF', 'getenv'):
        assert tok not in k


if __name__ == '__main__':
    main()
