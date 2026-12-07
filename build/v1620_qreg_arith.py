# -*- coding: utf-8 -*-
"""v1620-us4qreg 的算术底稿（四个 µs 格的成本分解 + 四步分差）。

只做算术，不碰任何算子文件。所有常数出处：
  tbest = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]   (build/_read_shot.py 口径)
  现状 µs = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]  (v940-c2vec)
  t0(B) = 3.466 + 0.0812·B (v579/v578 三点拟合)；B=20 ⇒ t0 = 5.090
  prep = 1.381 µs (v624 口径) ⇒ 地板 = 6.471 µs (AGENTS §0.8 ④)
  1.8 GHz；UB 标量访问 7.4 cycle (radius.cpp L1560 / v867 注释)
用法： python -X utf8 -B build\\v1620_qreg_arith.py
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

LB = math.log(1.5)
TB = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
T = [8.850, 7.240, 69.754, 584.988, 266.638, 385.774, 8.983, 7.297]
GHZ = 1.8e9
T0 = 3.466 + 0.0812 * 20
PREP = 1.381
FLOOR = T0 + PREP


def sc(t, tb):
    """四步：比值 → ÷ln1.5 → +1 → 100÷"""
    r = t / tb
    x = math.log(r) / LB
    y = 1.0 + x
    return 100.0 / y, (r, x, y)


def main():
    print('t0(20) = 3.466 + 0.0812*20 = %.3f µs ; prep = %.3f ; 地板 = %.3f µs'
          % (T0, PREP, FLOOR))
    print('\n== ① 四个 µs 格的成本分解（地板以上只剩多少）==')
    print('  %-4s %8s %8s %7s %8s %10s %10s' %
          ('格', 't µs', '地板', '机身µs', '机身占比', '机身/查询cyc', 'tbest'))
    nq_core = {'c1': 75.0 / 20, 'c2': 1.0, 'c7': 75.0 / 20, 'c8': 1.0}
    names = ['c1', 'c2', 'c7', 'c8']
    for nm, ci in zip(names, (0, 1, 6, 7)):
        body = T[ci] - FLOOR
        cyc = body * 1e-6 * GHZ / nq_core[nm]
        print('  %-4s %8.3f %8.3f %7.3f %7.1f%% %10.0f %10.3f'
              % (nm, T[ci], FLOOR, body, 100.0 * body / T[ci], cyc, TB[ci]))

    print('\n== ② 天花板重算（ALLROADS 用的是 t0-only 的 5.090，漏了 prep）==')
    print('  %-4s %10s %10s %10s %10s %10s' %
          ('格', '今日分', '机身归零', '改用5.090', 'ALLROADS', '差(ALLROADS-真)'))
    ceil_allroads = {'c1': 85.0, 'c2': 78.2, 'c7': 85.0, 'c8': 79.5}
    for nm, ci in zip(names, (0, 1, 6, 7)):
        s_now, _ = sc(T[ci], TB[ci])
        s_floor, _ = sc(FLOOR, TB[ci])
        s_t0, _ = sc(T0, TB[ci])
        print('  %-4s %10.2f %10.2f %10.2f %10.1f %10.2f'
              % (nm, s_now, s_floor, s_t0, ceil_allroads[nm],
                 ceil_allroads[nm] - s_floor))

    print('\n== ③ 本包：每(查询,块)删掉的 UB 标量往返 = 5~6 次 × 7.4 cycle ==')
    ev = {'c1': (6, 6 * 7.4), 'c2': (5, 5 * 7.4), 'c7': (6, 6 * 7.4), 'c8': (5, 5 * 7.4)}
    for nm, (n, cyc) in ev.items():
        print('  %-4s 删 %d 次/查询/块 ⇒ %.1f cycle/查询/块' % (nm, n, cyc))

    print('\n== ④ 预期逐格（nc = 每核扫过的 2048 点块数 = ceil(n/NB)，n 未知）==')
    print('  %-4s %3s %9s %9s %9s %8s %8s' %
          ('格', 'nc', '省 µs', '改后 µs', '省 %', '今日分', '改后分'))
    best = {}
    for nm, ci in zip(names, (0, 1, 6, 7)):
        n = ev[nm][0]
        cyc_per_chunk = ev[nm][1]
        for nc in (1, 2, 4, 8):
            save = nq_core[nm] * cyc_per_chunk * nc / GHZ * 1e6
            t2 = T[ci] - save
            s1, _ = sc(T[ci], TB[ci])
            s2, _ = sc(t2, TB[ci])
            best.setdefault(nm, []).append((nc, save, t2, 100.0 * save / T[ci], s1, s2))
            print('  %-4s %3d %9.4f %9.4f %8.2f%% %8.2f %8.2f'
                  % (nm, nc, save, t2, 100.0 * save / T[ci], s1, s2))

    print('\n== ⑤ 均分增量 = (Δc1+Δc2+Δc7+Δc8)/8（四步：两端各算一遍再相减）==')
    print('  %-3s %10s %10s %10s %10s' % ('nc', 'Δc1', 'Δc2', 'Δc7', 'Δc8'))
    for i, nc in enumerate((1, 2, 4, 8)):
        ds = [best[nm][i][5] - best[nm][i][4] for nm in names]
        mean = sum(ds) / 8.0
        print('  %-3d %10.3f %10.3f %10.3f %10.3f   均分 %+.3f'
              % (nc, ds[0], ds[1], ds[2], ds[3], mean))
    print('\n  发射门（AGENTS §0.6）：预期均分增益 > +0.5 才发。')


    print('\n== ⑥ 联合最优：t(B) = t0(B) + prep + ceil(m/B)·c_body/1.8e3 µs（B 是机身的因变量）==')
    print('   t0(B) = 3.466 + 0.0812·B ; prep = 1.381 ; 每格 c_body 取「现状 / 一半 / 1/4 / 对手 44」')
    mm = {'c1': 75, 'c2': 20, 'c7': 75, 'c8': 20}
    for nm, ci in zip(names, (0, 1, 6, 7)):
        base = T[ci] - FLOOR
        c_now = base * 1e-6 * GHZ / nq_core[nm]
        line = '  %-4s c_now=%6.0f cyc |' % (nm, c_now)
        for tag, cb in (('现状', c_now), ('÷2', c_now / 2), ('÷4', c_now / 4), ('44cyc', 44.0)):
            bestB, bestT = None, 1e9
            for B in range(1, 41):
                t0b = 3.466 + 0.0812 * B
                nqc = -(-mm[nm] // B)
                t = t0b + PREP + nqc * cb / 1800.0
                if t < bestT:
                    bestB, bestT = B, t
            s, _ = sc(bestT, TB[ci])
            line += ' %s:B=%d t=%.3f s=%.1f |' % (tag, bestB, bestT, s)
        print(line)
    print('  ⇒ 现状这一列与实测逐格重合（c1 8.850 / c2 7.240 / c7 8.983 / c8 7.297），')
    print('    因为 c_body 就是从实测反解出来的残差 ⇒ **它只能自证自洽，不是独立证据**。')


if __name__ == '__main__':
    main()
