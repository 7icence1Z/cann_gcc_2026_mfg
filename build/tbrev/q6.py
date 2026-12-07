# -*- coding: utf-8 -*-
"""第六实现 nglsdde 并入：重跑 Q1-Q5 的复算器（只读 ranking_0016.tsv）。

数据源：build/ranking_0016.tsv（lead 2026-12-05 05:14 拉取，150 行，含逐格 µs）。
tbest：用我们自己的判题回执（_read_shot.py 打印的 best_time），不用表内列最小值
（表内是"每队最好分那一发"，tbest 是全榜历史最小值，二者不同 —— c5 58.754 < 表内最小 58.787 即为证）。
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

LN15 = math.log(1.5)
TSV = r'D:\cann_gcc_2026_mfg\build\ranking_0016.tsv'
TB = [5.130, 4.450, 30.554, 78.863, 58.754, 30.931, 5.197, 4.587]
OURS = [6.890, 7.097, 63.061, 421.185, 196.500, 191.500, 7.057, 6.817]
NGL = 'nglsdde'
PAIRS = [('c2/c1', 1, 0), ('c7/c1', 6, 0), ('c8/c2', 7, 1),
         ('c3/c1', 2, 0), ('c4/c3', 3, 2), ('c5/c4', 4, 3), ('c6/c5', 5, 4)]


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def load():
    rows = []
    with open(TSV, encoding='utf-8-sig') as fh:
        for ln in fh:
            f = ln.rstrip('\n').split('\t')
            if len(f) < 13 or f[0] == 'rank':
                continue
            rows.append(dict(rank=int(f[0]), sc=float(f[1]), name=f[2], sid=f[3],
                             ct=f[4], t=[float(x) for x in f[5:13]]))
    return rows


def hdr(s):
    print('\n' + '=' * 100)
    print(s)
    print('=' * 100)


def main():
    raw = load()
    rows = [r for r in raw if min(r['t']) > 0]
    part = [r for r in raw if min(r['t']) <= 0]
    print('rows = %d（全 8 格有读数）/%d（表内总行）；剔掉的 %d 行含 0 读数（Skipped/未跑）'
          % (len(rows), len(raw), len(part)))
    if part:
        print('  示例：%s' % [(r['name'], r['t']) for r in part[:3]])
    print('tbest = %s' % TB)

    # ---------- 1. 表内自洽：列最小值 vs tbest ----------
    hdr('1. ranking_0016.tsv 自洽性：列最小值 vs 官方 tbest；按 tbest 重算分数 vs 平台分')
    for c in range(8):
        mn = min(r['t'][c] for r in rows)
        holder = [r['name'] for r in rows if abs(r['t'][c] - mn) < 1e-9][0]
        print('  c%d  列最小 %8.3f (%s)   官方 tbest %8.3f   %s'
              % (c + 1, mn, holder, TB[c], 'FOUND' if abs(mn - TB[c]) < 1e-9 else 'ghost(表外更小)'))
    worst = []
    for r in rows:
        d = [score(r['t'][c], TB[c]) for c in range(8)]
        r['mean'] = sum(d) / 8.0
        worst.append((abs(r['mean'] - r['sc']), r['name'], r['mean'], r['sc']))
    worst.sort(reverse=True)
    print('  重算均分 vs 平台分：max|残差| = %.4f（%s，重算 %.4f / 平台 %.2f）；中位 %.4f'
          % (worst[0][0], worst[0][1], worst[0][2], worst[0][3], sorted(w[0] for w in worst)[len(worst) // 2]))
    print('  残差 > 0.02 的行数 = %d / %d' % (sum(1 for w in worst if w[0] > 0.02), len(worst)))

    # ---------- 2. nglsdde 八格表 ----------
    hdr('2. nglsdde 八格：µs、t/tbest、单格分，与 donk / 我们逐格对照')
    n = [r for r in rows if r['name'] == NGL][0]
    dk = [r for r in rows if r['name'] == 'donk666'][0]
    print('  格   nglsdde      t/tbest  单格分 | donk666     我们        Δ(我-他)  Δ(他-donk)')
    for c in range(8):
        t = n['t'][c]
        print('  c%d  %9.3f   %6.4f  %6.2f | %9.3f  %9.3f  %+9.3f  %+8.3f'
              % (c + 1, t, t / TB[c], score(t, TB[c]), dk['t'][c], OURS[c], OURS[c] - t, t - dk['t'][c]))
    print('  均值 = %.2f（平台 %.2f，残差 %+.4f）' % (n['mean'], n['sc'], n['mean'] - n['sc']))
    print('  逐格倍数 %s' % ['%.2f' % (n['t'][c] / TB[c]) for c in range(8)])
    print('  我们倍数 %s' % ['%.2f' % (OURS[c] / TB[c]) for c in range(8)])

    # ---------- 3. 七个比值 + 带 ----------
    hdr('3. 七个形状固定比值：三队健康带（donk/amber/fvjowe）+ nglsdde / shuanglin / 我们')
    base = [r for r in rows if r['name'] in ('donk666', 'amber_68e1', 'fvjowe')]
    shl = [r for r in rows if r['name'] == 'shuanglin'][0]
    print('  比值    三队带          带宽 | nglsdde  偏离     z3 | shuanglin 偏离      z3 | 我们    偏离')
    zs_ngl, zs_shl = {}, {}
    for name, a, b in PAIRS:
        v = {r['name']: r['t'][a] / r['t'][b] for r in base}
        vals = [v[x['name']] for x in base]
        mu = sum(vals) / 3.0
        sd = math.sqrt(sum((x - mu) ** 2 for x in vals) / 2.0)
        rn = n['t'][a] / n['t'][b]
        rs = shl['t'][a] / shl['t'][b]
        ro = OURS[a] / OURS[b]
        zn = (rn - mu) / sd
        zsh = (rs - mu) / sd
        zs_ngl[name], zs_shl[name] = zn, zsh
        print('  %-7s [%.4f,%.4f] %5.1f%% | %7.4f %+6.2f%% %+5.2f | %8.4f %+7.2f%% %+5.2f | %7.4f %+7.2f%%'
              % (name, min(vals), max(vals), 100 * (max(vals) / min(vals) - 1),
                 rn, 100 * (rn / max(vals) - 1), zn,
                 rs, 100 * (rs / max(vals) - 1), zsh,
                 ro, 100 * (ro / max(vals) - 1)))
    print('  z 跨度：nglsdde %.2fσ [%+.2f,%+.2f]   shuanglin %.2fσ [%+.2f,%+.2f]'
          % (max(zs_ngl.values()) - min(zs_ngl.values()), min(zs_ngl.values()), max(zs_ngl.values()),
             max(zs_shl.values()) - min(zs_shl.values()), min(zs_shl.values()), max(zs_shl.values())))
    print('  破带(超 required 带宽外)计数：nglsdde %d / shuanglin %d'
          % (sum(1 for k in zs_ngl if abs(zs_ngl[k]) > 3), sum(1 for k in zs_shl if abs(zs_shl[k]) > 3)))

    # ---------- 4. 全榜 c4/c3 分布 ----------
    hdr('4. 全榜 150 行的 c4/c3 分布（回答"6.68 是不是这道题的天然属性"）')
    rat = sorted(((r['t'][3] / r['t'][2]), r['name'], r['sc']) for r in rows)
    print('  最小 %.4f (%s)   最大 %.4f (%s)' % (rat[0][0], rat[0][1], rat[-1][0], rat[-1][1]))
    for p in (10, 25, 50, 75, 90, 95, 99):
        i = min(len(rat) - 1, int(round(p / 100.0 * len(rat))) - 1)
        print('  P%-3d = %7.4f  (%s, 分 %.2f)' % (p, rat[i][0], rat[i][1], rat[i][2]))
    our_r = OURS[3] / OURS[2]
    below = sum(1 for x in rat if x[0] < our_r)
    print('  我们 c4/c3 = %.4f ⇒ 全榜分位 %.1f%%（%d/%d 行比我们低）' % (our_r, 100.0 * below / len(rat), below, len(rat)))
    big = [x for x in rat if x[0] > 4.0]
    print('  ratio > 4.0 的行数 = %d / %d' % (len(big), len(rat)))
    print('  其中总分 >= 79 的：%s' % [(x[1], round(x[0], 2), x[2]) for x in big if x[2] >= 79] or 'none')
    comp = [x for x in rat if x[2] >= 79]
    print('  竞争集(分>=79) 的 ratio 范围：%s' % [(x[1], round(x[0], 3)) for x in comp])
    print('  竞争集(分>=70) 的行数 = %d' % sum(1 for r in rows if r['sc'] >= 70))

    # ---------- 5. Q1 重算 ----------
    hdr('5. Q1 重算：nglsdde c1 的残差预算（地板 3.860 / 空核 3.547）')
    for nm, t1 in (('nglsdde', n['t'][0]), ('donk', dk['t'][0]), ('我们', OURS[0])):
        cyc = (t1 - 3.860) * 1803.0
        print('  %-8s c1 %7.3f 残差 %7.0f cycle  /153600 %8.5f  /8192 %7.4f  vs 我们 0.3103 = %.3fx'
              % (nm, t1, cyc, cyc / 153600, cyc / 8192, (cyc / 8192) / 0.3103))
        print('           机身+入口 上界 = %.3f µs（用空核 3.547）' % (t1 - 3.547))

    # ---------- 6. Q4 二分 ----------
    hdr('6. Q4 二分：Δ = 我们 − T_lead（判据 1.977 / 闭合 1.620）')
    print('  格   我们      nglsdde   Δ(我-他) 判据 | donk     Δ(我-donk) 判据')
    for c in range(8):
        d1 = OURS[c] - n['t'][c]
        d2 = OURS[c] - dk['t'][c]
        print('  c%d %8.3f %9.3f %9.3f  %-4s | %8.3f %9.3f  %-4s'
              % (c + 1, OURS[c], n['t'][c], d1, 'ENTRY' if d1 <= 1.977 else 'ALGO',
                 dk['t'][c], d2, 'ENTRY' if d2 <= 1.977 else 'ALGO'))

    # ---------- 7. Q5 重算目标 ----------
    hdr('7. Q5 目标重算：用第六实现的比值作 band 中心')
    c3 = OURS[2]
    c4 = (n['t'][3] / n['t'][2]) * c3
    c5 = (n['t'][4] / n['t'][3]) * c4
    print('  c4 = (c4/c3=%.4f) × c3(%.3f) = %.1f µs   → 单格分 %.2f（现 19.49）'
          % (n['t'][3] / n['t'][2], c3, c4, score(c4, TB[3])))
    print('  c5 = (c5/c4=%.4f) × c4 = %.1f µs          → 单格分 %.2f（现 25.14）'
          % (n['t'][4] / n['t'][3], c5, score(c5, TB[4])))
    for t6 in (n['t'][5], shl['t'][5], 53.277, 104.0):
        print('  c6 目标 %8.3f µs → 单格分 %6.2f（现 18.19，Δ %+6.2f；均分 %+.3f）'
              % (t6, score(t6, TB[5]), score(t6, TB[5]) - 18.19, (score(t6, TB[5]) - 18.19) / 8.0))
    mean_now = sum(score(OURS[c], TB[c]) for c in range(8)) / 8.0
    print('  我们当前均分 = %.3f' % mean_now)


main()
