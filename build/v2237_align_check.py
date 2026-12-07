# -*- coding: utf-8 -*-
# [v2237] 掩码铺设的对齐/边界全域核查：nw3 ∈ [1,192]（nvu <= 2048 ⇒ nw3 = ceil(3n/32)）
# 判据：① spw 是 8 字（32 B）整数倍且 >= 24；② 每个 Adds 的 dst 字偏移 k 是 8 的倍数；
#       ③ 按硬件 8 字写粒度圆整后的写尾 <= spw；④ 3*spw <= 2048 字（oIX 区 8 KB）。
bad = []
worst = (0, 0, 0)
for nw3 in range(1, 193):
    spw = (nw3 + 7) & ~7
    if spw < 24:
        spw = 24
    if spw % 8 != 0:
        bad.append(('spw 未对齐', nw3, spw))
    if 3 * spw > 2048:
        bad.append(('越 oIX 区', nw3, spw))
    tail_used = 24                                   # 种子 24 字
    for k in range(24, nw3, 24):                     # k: 24,48,96 (k <<= 1)
        pass
    k = 24
    while k < nw3:
        nb = min(nw3 - k, k)
        if k % 8 != 0:
            bad.append(('k 未对齐', nw3, k))
        tail = k + ((nb + 7) & ~7)                   # 8 字写粒度圆整后的真实写尾
        tail_used = max(tail_used, tail)
        k <<= 1
    if tail_used > spw:
        bad.append(('写尾越界', nw3, spw, tail_used))
    worst = max(worst, (tail_used, nw3, spw))

print('nw3 全域 1..192：违规 %d 条' % len(bad))
for b in bad[:10]:
    print('  ', b)
print('最大写尾 = %d 字（nw3=%d, spw=%d）；最大 3*spw = %d 字 = %d B <= 8192 B'
      % (worst[0], worst[1], worst[2],
         max(3 * max(24, (x + 7) & ~7) for x in range(1, 193)),
         max(3 * max(24, (x + 7) & ~7) for x in range(1, 193)) * 4))
print('判题相关的三点：n=448 ⇒ nw3=42, spw=48, 轮数 1；n=1024 ⇒ 96/96/1；n=2048 ⇒ 192/192/2')
for n in (448, 1024, 2048):
    nw3 = (3 * n + 31) // 32
    spw = max(24, (nw3 + 7) & ~7)
    rounds = 0
    k = 24
    while k < nw3:
        rounds += 1
        k <<= 1
    print('  n=%-5d nw3=%-3d spw=%-3d Adds 轮数=%d  通道跨度=%d B' % (n, nw3, spw, rounds, spw * 4))
assert not bad, bad
print('RESULT: ALIGN OK')
