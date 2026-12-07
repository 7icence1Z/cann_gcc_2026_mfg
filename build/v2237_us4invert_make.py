# -*- coding: utf-8 -*-
# =====================================================================
# [v2237-us4-d3gmask-nosync] —— 掩码铺设内联：µs 路径 0 道 `PIPE_ALL`、轮数随 nw3 自适应
#
# ⚠️ 本脚本自包含（不 import 其它 build/*.py）：`build/v2235_make.py` 在 00:07:31 被别的 agent
#    覆盖成了另一套 E1/E2/E3 设计（AGENTS §8.3 并发串味坑）⇒ 旧锚点已不可用。
#    现改从**落盘的 v2235 包**按标记切锚点，并校验父包 md5。
#
# 两个亏（lead 复核 L761–794 抓到）：
#   ① `RadiusBuildDeintMask<3>` 内部 4 道 `PipeBarrier<PIPE_ALL>()`（每通道种子后 1 道 ×3 + 末尾 1 道）。
#      它被调用在 `RadiusSmallDirect` 的 `else` 支 —— 位置**在 `rawY` 的 `MTE2_S`（L2552）之前**
#      ⇒ 每一次 `PIPE_ALL` 都会把在飞的 y DMA 排干，正好抵消 `v2230` 省下的 0.4~0.6 µs。
#   ② 固定 `nwtot = 192` ⇒ n=448（nw3=42）要白跑 48→96 两轮 `Adds`。
#
# 药：20 行内联进 `else` 支 ——
#   · `nw3 = ceil(3·nvu/32)`；`spw = max(24, round8(nw3))`（8 字 = 32 B 对齐，且容纳 24 字种子）
#   · 三通道**先一起**做完 `seed = 24` 字的标量 `SetValue`，**只发 1 次** `S_V`（不是 3 道 `PIPE_ALL`）
#   · `for (k = 24; k < nw3; k <<= 1)`，3 通道 `Adds` + `PipeBarrier<PIPE_V>()`
#   ⇒ nw3=42 ⇒ **只有 k=24 一轮**；nw3=192 ⇒ 24/48/96 三轮。⇒ µs 路径 `PIPE_ALL` = **0**。
#
# 对齐不变式（与 v2235 同一套，逐点验过）：
#   · `off = p·spw`、`spw % 8 == 0`、`k ∈ {24,48,96}`（24 的倍数）⇒ 所有 `Adds` 基址 = 96 B 整数倍；
#   · 写尾 = `k + nb = min(2k, nw3) ≤ nw3 ≤ spw`；硬件按 8 字粒度多写的尾巴落在 `round8(nw3) ≤ spw` 内；
#   · 缓冲 `3·spw ≤ 576 字 ≤ 2048 字`（`oIX` 区 8 KB）。
# =====================================================================
import hashlib
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2235-us4-d3gmask-fix')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2237-us4-d3gmask-nosync')
FILES = ['op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_host/radius.cpp']
SRC_MD5 = '643243781f46c031066092a07d521279'   # v2235 kernel（间 enemy 校验，防父包被并发改写）

MARK0 = '        //   ===== [v2235 · 唯一变量]'
MARK1 = '        const uint32_t nacnt = nvu * 3u;'

NEW = """        //   ===== [v2237 · 唯一变量] 周期-3 掩码**内联铺设**：µs 路径零 `PIPE_ALL`、轮数随 nw3 自适应 =====
        //   word `w` 的 bit `i` ⇒ 源 lane `L = 32w+i`，命中 `L % 3 == c`（c=0/1/2 → x/y/z）。
        //   三个字 = 96 lane = 32 个 3D 点 = 一周：x=0x49249249 / y=0x92492492 / z=0x24924924；
        //   y、z 只是同一周期序列的起点位移一/两个字。
        //   ⚠️ 与 v2235 的两处差别：① 不用 `RadiusBuildDeintMask`（它内部 4 道 `PIPE_ALL` 会在此处
        //      排干在飞的 `rawY` MTE2 —— 其 `MTE2_S` 闸在 L2552，本段在它之前）；改为**一次** `S_V`；
        //      ② 通道长度 `spw` 随 `nw3` 走（n=448 ⇒ 48 字，只需 k=24 一轮），不再固定 192。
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
"""


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def main():
    k = rd(os.path.join(SRC, FILES[0]))
    h = hashlib.md5(k.encode('utf-8')).hexdigest()
    if h != SRC_MD5:
        raise SystemExit('[FATAL] 父包 v2235 kernel md5 = %s，期望 %s ⇒ 父包被并发改写，停止' % (h, SRC_MD5))
    if k.count(MARK0) != 1 or k.count(MARK1) != 1:
        raise SystemExit('[FATAL] 标记命中 %d / %d（各要求 1）' % (k.count(MARK0), k.count(MARK1)))
    i0 = k.index(MARK0)
    i1 = k.index(MARK1)
    if i1 <= i0:
        raise SystemExit('[FATAL] 标记顺序反了')
    old = k[i0:i1]
    for must in ('RadiusBuildDeintMask<3>(ixs, nwtot3);', 'mkc = ixs[2u * nwtot3];'):
        if must not in old:
            raise SystemExit('[FATAL] 旧块里缺 %s' % must)

    os.makedirs(DST, exist_ok=True)
    for f in FILES:
        os.makedirs(os.path.dirname(os.path.join(DST, f)), exist_ok=True)
        wr(os.path.join(DST, f), rd(os.path.join(SRC, f)))
    k = k[:i0] + NEW + k[i1:]
    wr(os.path.join(DST, FILES[0]), k)

    tot = 0
    for f in FILES:
        s = rd(os.path.join(DST, f))
        tot += len(s.encode('utf-8'))
        print('%-34s %7d B  md5 %s' % (f.replace('op_', ''), len(s.encode('utf-8')),
                                       hashlib.md5(s.encode('utf-8')).hexdigest()))
    print('total %d B' % tot)
    print('CRLF=%d  PIPE_ALL(全文件)=%d  PIPE_ALL@µs=%d  Gather(=%d  GatherMask(=%d'
          % (k.count('\r\n'), k.count('PipeBarrier<PIPE_ALL>'),
             sum(1 for i, ln in enumerate(k.split('\n'), 1)
                 if 'PipeBarrier<PIPE_ALL>' in ln and 2280 <= i <= 2950),
             len([1 for i, ln in enumerate(k.split('\n'), 1) if 'Gather(' in ln and 2280 <= i <= 2950]),
             k.count('GatherMask(')))
    seg = k[k.index(MARK0.replace('[v2235', '[v2237')):]
    seg = seg[:seg.index('nacnt = nvu * 3u')]
    code = '\n'.join(ln for ln in seg.split('\n') if not ln.lstrip().startswith('//'))
    assert 'RadiusBuildDeintMask' not in code, '掩码段仍有助手调用'
    assert 'PIPE_ALL' not in code, '掩码段仍有 PIPE_ALL'
    assert code.count('SetFlag<HardEvent::S_V>(0);') == 1, '掩码段 S_V 必须恰好一次'
    assert code.count('PipeBarrier<PIPE_V>()') == 1, '掩码段只应有倍长循环里一道 PIPE_V'
    print('掩码段：S_V×1 / PIPE_ALL×0 / 助手调用×0 ✓')
    for tok in ('PRINTF', 'getenv'):
        assert tok not in k
    print('OK')


if __name__ == '__main__':
    main()
