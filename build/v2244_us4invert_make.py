# -*- coding: utf-8 -*-
# =====================================================================
# [v2244-us4-combo] —— 两条正交 µs-4 收益合包
#   母包 = `ops/radius/v2242-us4-floor/`（kernel 24A5B8C1FB6D9BD937F9088629A3CA0E）
#          已经含：H5 低核数 `B=15/6`、H7 `bx>1 && by>1` 修复、E3（`RadiusTile4Scan` 从 `SMALL_US`
#          实例化切掉）、E1/E2（两处出口 `PIPE_ALL` → 精确事件）
#   移植 = 我 `v2237-us4-d3gmask-nosync` 的 `RadiusSmallDirect` 内 `DD == 3` **周期-3 用户掩码 +
#          `GatherMask`** 解交错（`seed = lcm(3,8) = 24`、`spw = max(24, round8(nw3))`、
#          只发 1 次 `S_V`、0 道 `PIPE_ALL`、0 次 `Gather`）。
#
# 为什么要合：两者改的是**不同格子的不同成本**（大体上互不相交）：
#   · v2242 的 H5/H7/E3 改的是**核数与实例化**（c1/c2/c7/c8 的 `B` 与 MS 臂剔除）、E1/E2 改的是
#     `RadiusSmallDirect` 的**两处出口屏障**（毒尾处、函数出口）；
#   · v2237 改的是 `RadiusSmallDirect` 里头**`DD == 3` 的解交错机制**（`prep` 的 0.888 µs 那段）。
#   重叠点只有一个：两者都动 `RadiusSmallDirect`，但一个动屏障、一个动解交错，锚点不相交。
#
# 母包不含 `K_MAX_SHAPE_DIM`（已断言）—— 那个旋钮被 lead 永久封杀。
# =====================================================================
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2242-us4-floor')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2244-us4-combo')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
SRC_KERNEL_MD5 = '24a5b8c1fb6d9bd937f9088629a3ca0e'

# ① 注释：薄路径的解交错不再"原样保留 Gather"
H0_OLD = "    //   ===== [v2006 · 动作 4] 解交错：`DD == 2` 走 `GatherMask`，`DD == 3` **原样保留 `Gather`** ====="
H0_NEW = ("    //   ===== [v2244 · 动作 4] 解交错：`DD == 2`（偶/奇内置掩码）与 `DD == 3`（周期-3 掩码）\n"
          "    //   **都**走用户掩码 `GatherMask`；`DD == 3` 不再造 `ix` 字节下标表、不再调 `Gather` =====")

# ② 为 `Gather` 服务的 `ix` 字节下标表倍长退役（表已无人读）
H1_OLD = "        if constexpr (DD != 2) { Adds(ixs[sp], ixs, (int32_t)sp * st, c8); }\n"
H1_NEW = ("        // [v2244] `DD == 3` 的 `Gather` 已换成周期-3 `GatherMask` ⇒ 字节下标表无人读，\n"
          "        //   这里只剩 `ixf` 倍长（它仍被掩码链读，L2690/L2718）。\n")

# ③ `DD == 3` 的 else 支整体换机身（逐字来自 v2237）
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
        //   ===== [v2244 · 从 v2237 移植] `D=3` 解交错：周期-3 用户掩码 + `GatherMask` =====
        //   word `w` 的 bit `i` ⇒ 源 lane `L = 32w+i`，命中 `L % 3 == c`（c=0/1/2 → x/y/z）。
        //   三个字 = 96 lane = 32 个 3D 点 = 一整个周期：x=0x49249249 / y=0x92492492 / z=0x24924924；
        //   y、z 只是同一周期序列的起点位移一/两个字。
        //   一、掩码铺设：种子 24 字（= lcm(3,8)：3 的倍数保周期、8 的倍数保 32 B）+ `k = 24,48,96`
        //       倍长，全部 `Adds` 的 dst 基址 = 96/192/384 B ⇒ **严格 32 B 对齐**；
        //       三通道种子先一起做完，**只发一次** `S_V`（此处 `rawY` 的 MTE2 还在飞，不能发 `PIPE_ALL`）。
        const uint32_t nw3 = (nvu * 3u + 31u) / 32u;              // ceil(3n/32) <= 192（nvu <= 2048）
        uint32_t spw = (nw3 + 7u) & ~7u;                          // 8 字 = 32 B 对齐
        if (spw < 24u) { spw = 24u; }                             // 至少装得下 24 字种子
        const int32_t W0 = (int32_t)0x49249249;
        const int32_t W1 = (int32_t)0x92492492;
        const int32_t W2 = (int32_t)0x24924924;
        for (uint32_t p = 0u; p < 3u; ++p) {
            const uint32_t off = p * spw;
            const int32_t a0 = (p == 0u) ? W0 : ((p == 1u) ? W1 : W2);
            const int32_t a1 = (p == 0u) ? W1 : ((p == 1u) ? W2 : W0);
            const int32_t a2 = (p == 0u) ? W2 : ((p == 1u) ? W0 : W1);
            for (uint32_t j = 0u; j < 24u; ++j) {                 // seed = lcm(3, 8) = 24 字
                const uint32_t r = j % 3u;
                ixs.SetValue(off + j, (r == 0u) ? a0 : ((r == 1u) ? a1 : a2));
            }
        }
        SetFlag<HardEvent::S_V>(0);                               // S(72 次种子写) → V(倍长)，**只此一次**
        WaitFlag<HardEvent::S_V>(0);
        for (uint32_t k = 24u; k < nw3; k <<= 1) {
            const uint32_t urem = nw3 - k;
            const uint32_t nb   = (urem < k) ? urem : k;
            Adds(ixs[k], ixs, 0, (int32_t)nb);                    // 基址 96 B 的整数倍
            Adds(ixs[spw + k], ixs[spw], 0, (int32_t)nb);
            Adds(ixs[2u * spw + k], ixs[2u * spw], 0, (int32_t)nb);
            PipeBarrier<PIPE_V>();                                // 下一轮源含刚写过的尾段
        }
        LocalTensor<int32_t> mka = ixs;
        LocalTensor<int32_t> mkb = ixs[spw];
        LocalTensor<int32_t> mkc = ixs[2u * spw];
        //   二、三通道解交错：`GatherMask` 输出长度 = 掩码在 `3*nvu` lane 上的 popcount = `nvu`
        //       ⇒ 只写 `[0, nvu)`，末字多出的高位不被检查（无需截断）。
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
        //   三、毒尾 `[nvu, al)`：与 `DD == 2` 支同法（`S_V` 精确事件，不用 `PIPE_ALL`）。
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
    k = rd(os.path.join(SRC, FILES[0]))
    h = hashlib.md5(k.encode('utf-8')).hexdigest()
    if h != SRC_KERNEL_MD5:
        raise SystemExit('[FATAL] 母包 kernel md5 = %s，期望 %s ⇒ 母包被改过/并发改写' % (h, SRC_KERNEL_MD5))
    for f in FILES:
        s = rd(os.path.join(SRC, f))
        if 'K_MAX_SHAPE_DIM' in s:
            raise SystemExit('[FATAL] 母包 %s 含被封杀的 K_MAX_SHAPE_DIM' % f)
    k = sub1(k, H0_OLD, H0_NEW, 'H0')
    k = sub1(k, H1_OLD, H1_NEW, 'H1')
    k = sub1(k, H2_OLD, H2_NEW, 'H2')

    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
    for f in FILES:
        wr(os.path.join(DST, f), k if f == FILES[0] else rd(os.path.join(SRC, f)))

    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        tot += len(s.encode('utf-8'))
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), len(s.encode('utf-8')),
                                       hashlib.md5(s.encode('utf-8')).hexdigest()))
    print('total %d B (limit 390000, 余量 %d)' % (tot, 390000 - tot))
    mus = k.count('[v2244 · 从 v2237 移植]')
    print('CRLF=%d  PIPE_ALL(全文件)=%d  PIPE_ALL@薄路径=%d  Gather@薄路径=%d  GatherMask(=%d'
          % (k.count('\r\n'), k.count('PipeBarrier<PIPE_ALL>'),
             sum(1 for i, ln in enumerate(k.split('\n'), 1)
                 if 'PipeBarrier<PIPE_ALL>' in ln and 2289 <= i <= 2930),
             len([1 for i, ln in enumerate(k.split('\n'), 1) if 'Gather(' in ln and 2289 <= i <= 2930]),
             k.count('GatherMask(')))
    for tok, want in (('K_MAX_SHAPE_DIM', 0), ('PRINTF', 0), ('getenv', 0)):
        got = k.count(tok)
        if got != want:
            raise SystemExit('[FATAL] %s = %d（期望 %d）' % (tok, got, want))
    if mus != 1:
        raise SystemExit('[FATAL] 移植标记命中 %d 次' % mus)
    if k.count('PipeBarrier<PIPE_ALL>') != 133:
        raise SystemExit('[FATAL] 全文件 PIPE_ALL 数变了：%d（母包 133）' % k.count('PipeBarrier<PIPE_ALL>'))
    host = rd(os.path.join(DST, 'op_host/radius.cpp'))
    if host.count('currentWorkspace[0] = 0;') != 1:
        raise SystemExit('[FATAL] host 的 currentWorkspace[0] = 0 不在')
    print('OK')


if __name__ == '__main__':
    main()
