# -*- coding: utf-8 -*-
"""v196-emeter / v197-mmeter 的读数复算器（纯算术，不碰判题）。

§1  v196：p = C/(2E)，C = min(40, E/2) ⇒ E ≥ 80 时 E = 20/p
§2  5 位小数打印的分辨率：哪些 E 会撞到同一个 p（唯一可逆区间到哪）
§3  v197：p = (K + Z)/(2E)，Z = E/160 ⇒ 已知 E 后 K = 2Ep − Z
输出写到 build/shapemeter/_decode.txt（同时打到 stdout）。
"""
from __future__ import annotations
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent
L = []


def w(s=''):
    print(s)
    L.append(s)


def c_of(E):
    c = 40
    if c > E // 2:
        c = E // 2
    return c


def p196(E):
    c = c_of(E)
    return c / (2 * E)


def f5(x):
    return '%.5f' % x


w('=' * 74)
w('v196-emeter：p = C/(2E)，C = min(40, E/2) ⟹ E >= 80 时 E = 20/p')
w('=' * 74)
w('%8s %6s %10s %10s %s' % ('E=M*K', 'C', 'p', '打印', 'E=20/p 回代'))
for E in (80, 100, 160, 200, 320, 400, 480, 500, 640, 720, 960, 1200, 1600, 2000, 2400, 3200, 4800):
    p = p196(E)
    back = 20 / p if E >= 80 else float('nan')
    w('%8d %6d %10.6f %10s %s' % (E, c_of(E), p, f5(p),
                                  ('%.3f' % back) if E >= 80 else '—'))

w('')
w('---- 5 位小数打印后是否仍可分辨（E >= 160，v186 已排除 E = 80）----')
prev = None
last_adj = None
for E in range(160, 8193):
    if prev is not None and f5(p196(E)) == f5(p196(prev)):
        last_adj = prev
        break
    prev = E
w('相邻 E 仍可分辨的最大 E = %s（再大就撞：δE ≈ E²·1e-5/20）' % (last_adj if last_adj else '>= 8192'))
# v186 只允许 E = 160·j，看这个子集里有没有撞车
grp = {}
for j in range(1, 51):
    grp.setdefault(f5(p196(160 * j)), []).append(160 * j)
bad = {k: v for k, v in grp.items() if len(v) > 1}
w('E = 160·j（j = 1..50，即 160..8000）内部撞车：%s' % ('无' if not bad else bad))
w('分辨率：δE ≈ E²·1e-5/20 —— E=160 时 ±%.3f，E=2400 时 ±%.2f（候选间距 160 ⇒ 够用）'
  % (160 ** 2 * 1e-5 / 20, 2400 ** 2 * 1e-5 / 20))
w('⚠️ E <= 80 时 C = E//2 ⇒ p ≈ 0.25（偶 E 恰 0.25、奇 E 略低），这一段**不可定值**；')
w('   所以读数 < 0.25 ⇔ E > 80，读数 ≈ 0.25 ⇔ E 很小（报异常）。')

w('')
w('=' * 74)
w('v196b-emeter-end：校准区挪到末尾 ⇒ 一炮同时读 E 与 row0 坐标系')
w('=' * 74)
w('  H_global    （row0 = 全局 i）     ⇒ matched = C        ⇒ p = 20/E')
w('  H_local_both（row0 = i - py[b]） ⇒ matched = A 区空槽数 ⇒ p = ne/(2E)')
w('  ⚠️ ne = C（A 区全空）时两条读法撞车 ⇒ 只在"A 区被命中槽主导"时有判别力。')
for E in (160, 320, 256, 192):
    C = c_of(E)
    q = 159.0 / 160.0          # 用例 2 的槽填充率（v186 实测 1/160 空）
    w('-- E = %d（C = %d，A 区 %d 槽；填充率 %.5f）--' % (E, C, C, q))
    w('   H_global     ⇒ p = %s' % f5(C / (2 * E)))
    p_noempty = q ** C
    for ne in range(0, 4):
        pk = math.comb(C, ne) * (q ** (C - ne)) * ((1 - q) ** ne)
        tag = ' ← 与 H_global 撞车（探针变瞎）' if ne == C else ''
        w('   H_local_both, A 区空槽 = %d ⇒ p = %-9s 先验 %.1f%%%s'
          % (ne, f5(ne / (2 * E)), 100 * pk, tag))
    w('   P(A 区无空槽) = %.5f^%d = %.1f%%（"p = 0" 的先验概率）'
      % (q, C, 100 * p_noempty))
    w('')

w('')
w('=' * 74)
w('v197-mmeter：p = (K + Z)/(2E)，Z = E/160')
w('=' * 74)
for E in (160, 320):
    z = E // 160
    w('-- E = %d（Z = %d）--' % (E, z))
    rows = []
    for M in (1, 2, 4, 5, 8, 10, 16, 20, 32, 40):
        K = E // M
        if K * M != E or K == 0:
            continue
        p = (K + z) / (2 * E)
        rows.append((p, M, K))
    for p, M, K in sorted(rows, reverse=True):
        w('   (M=%3d, K=%3d) ⇒ matched = K+Z = %3d ⇒ p = %s' % (M, K, K + z, f5(p)))
    ps = [f5(p) for p, _, _ in rows]
    w('   撞车: %s' % ('无' if len(set(ps)) == len(ps) else '有'))
    w('')

w('=' * 74)
w('反解示例（发炮后照着填）：')
w('  v196 读 0.12500 ⇒ E = 20/0.125 = 160；读 0.06250 ⇒ E = 320；读 0.00833 ⇒ E ≈ 2400')
w('  v196b 读 0.12500 ⇒ E = 160 且 row0 是全局号；读 0.06250 ⇒ E = 320 且 row0 全局')
w('  v196b 读 0.00000 或 0.00313 ⇒ row0 是批内局部号（0.00313 = 1/320，即 A 区 1 个空槽，p=0 更常见）')
w('  v196b 读 ≈0.70 ⇒ 门控没开（用例 2 的 by == 1）；读 0.25000 ⇒ E ≤ 80，钳断，报异常')
w('  v197 读 0.10312 且 v196 给 E=160 ⇒ matched = round(0.10312*320) = 33 ⇒ K = 33 − 1 = 32 ⇒ M = 160/32 = 5')
w('=' * 74)

with open(OUT / '_decode.txt', 'w', encoding='utf-8', newline='\n') as fh:
    fh.write('\n'.join(L) + '\n')
