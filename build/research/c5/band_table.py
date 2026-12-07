# -*- coding: utf-8 -*-
"""c5 研究 · 带宽/周期表（同单位并排 c4/c5/c6，另附 c1/c2/c3/c7/c8）

输入分三层，全部标来源：
  [真机] = 判题平台读数（build/shots_cache.json / handoff/ours/REPLY_1121.md）
  [真机仪] = devlab 微基准（build/devlab/notes/F16_THROUGHPUT.md）
  [推断] = 由上面两层算出来，不是测出来的

用法： python -X utf8 -B build/research/c5/band_table.py
"""
import math
import sys

# ---------------- 真机常数 ----------------
F = 1.803e9        # 主频 Hz
CORES = 40
HBM = 650e9        # 聚合 HBM 上限 B/s（REPLY §14.2，真机测）
UB_PEAK = 232.0    # B/cyc/核，UB 有效带宽（F16_THROUGHPUT: 12 KB Cast=51.9 cyc / 24 KB 三平面趟=103.7 cyc）
CYC_PAIR_2048_DD2 = 1266.0   # 真机 f16mb rig，NB=2048、DD=2 的整对价
PLANES_KB = 8.0    # 一条 2048-lane fp32 向量趟 = 8 KB

# 真机读数：ours = v431-pairnb（第 202 炮），tbest = 官方实时榜首
OURS = {'c1': 19.140, 'c2': 15.504, 'c3': 75.600, 'c4': 1559.979,
        'c5': 1010.423, 'c6': 507.733, 'c7': 29.894, 'c8': 18.443}
TBEST = {'c1': 6.850, 'c2': 4.673, 'c3': 35.377, 'c4': 103.879,
         'c5': 88.281, 'c6': 58.321, 'c7': 6.830, 'c8': 5.013}
# 真机仪：第 201 炮 v438-pchunk 的 P（全 40 核的 (查询, 块) 对数）
P = {'c1': 123, 'c2': 0, 'c3': 2585, 'c4': 73000, 'c5': 53000, 'c6': 32000, 'c7': 97, 'c8': 9}
P_ERR = 0.21       # P×1266 与 µs÷40 两把尺互校验差（REPLY §11.1）
# 真机仪：第 200 炮 v437-mprobe 的 m（查询总数）；c1/c7 只判 ≲130
M = {'c1': 117, 'c2': 20, 'c3': 1210, 'c4': 26000, 'c5': 5100, 'c6': 52000, 'c7': 69, 'c8': 28}
M_ERR = 0.03
SHAPE = {  # DD, fp16, k, NB, n 用值（n 只有 c4 反解出来了 = m；其余 ≤131071）
    'c1': (3, False, 32, 2048), 'c2': (2, False, 32, 512),
    'c3': (2, True, 64, 2048),  'c4': (2, False, 64, 2048),
    'c5': (3, True, 64, 2048),  'c6': (2, False, 32, 512),
    'c7': (3, True, 32, 2048),  'c8': (2, True, 32, 2048),
}
CELLS = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']


def planes_d2(DD, NB):
    """d2 链搬了多少 KB（F16_THROUGHPUT: Adds=3 平面、Mul=2 平面；
    D 维序见 radius.cpp L1180-1189。一套 2048-lane 平面 = 8 KB。）"""
    seq = [3, 2]
    for _ in range(1, DD):
        seq += [3, 2, 3]
    return sum(seq) * PLANES_KB * (NB / 2048.0)


def nplanes(DD):
    seq = [3, 2]
    for _ in range(1, DD):
        seq += [3, 2, 3]
    return sum(seq)


def score(r):
    return 100.0 / (1.0 + math.log(r) / math.log(1.5))


def main():
    core_cyc = {}
    print('=== T1 逐格：周期 / 对 / 点 / cyc-per-对 / cyc-per-点 ===')
    print('%-4s %-4s %-11s %-9s %-9s %-9s %-9s %-10s'
          % ('格', 'D/16', '我们 µs', '核千周期', '对数/核', 'cyc/对',
             '块/查询', 'cyc/查询'))
    rows = {}
    for c in CELLS:
        DD, h, k, NB = SHAPE[c]
        cc = OURS[c] * 1e-6 * F
        core_cyc[c] = cc
        pc = P[c] / float(CORES)
        cpp = cc / pc if pc > 0 else float('nan')
        bpq = P[c] / float(M[c]) if M[c] else float('nan')
        cpq = cc / (M[c] / float(CORES)) if M[c] else float('nan')
        rows[c] = dict(DD=DD, h=h, k=k, NB=NB, cc=cc, pc=pc, cpp=cpp, bpq=bpq, cpq=cpq)
        print('%-4s %-4s %-11.3f %-9.1f %-9.1f %-9.0f %-9.2f %-10.0f'
              % (c, '%d/%s' % (DD, '16' if h else '32'), OURS[c], cc / 1e3,
                 pc, cpp, bpq, cpq))

    print('\n=== T2 UB 流（向量管）===')
    print('%-4s %-8s %-8s %-9s %-9s %-10s %-10s %-8s'
          % ('格', 'd2平面', 'd2 KB', '整对 KB', '总流 MB', '有效 B/cyc', '峰值 B/cyc', '占峰值'))
    for c in CELLS:
        r = rows[c]
        DD, NB = r['DD'], r['NB']
        sc = NB / 2048.0
        d2 = planes_d2(DD, NB)   # 已是 KB
        # CompareScalar: 读 d2 8 KB + 写掩码 (NB/8+32) B；GatherMask: 读表 4NB + 读掩码 + 写 sel 4NB
        cmp_kb = NB * 4 / 1024.0 + (NB / 8.0 + 32) / 1024.0
        gm_kb = (NB * 4 * 2) / 1024.0 + (NB / 8.0 + 32) / 1024.0
        per_block = 144.0 * sc   # DMA+Cast+3×Duplicate+3×Gather（每块一次，按 m/核 摊）
        m_core = M[c] / float(CORES)
        pair_kb = d2 + cmp_kb + gm_kb + per_block / max(m_core, 1.0)
        tot_mb = pair_kb * 1024 * r['pc'] / 1e6
        eff = pair_kb * 1024 / r['cpp'] if r['cpp'] == r['cpp'] else 0
        r['ub_kb'] = pair_kb
        r['ub_eff'] = eff
        print('%-4s %-8.0f %-8.0f %-9.0f %-9.1f %-10.0f %-10.0f %-8.0f%%'
              % (c, nplanes(DD), d2, pair_kb, tot_mb, eff, UB_PEAK,
                 100.0 * eff / UB_PEAK))

    print('\n=== T3 GM/HBM 流 ===')
    print('说明：x 只从 HBM 读一次（208–416 KB 全在 L2 里，40 核共享），out 由 40 核分摊；'
          '二者都按 HBM 聚合口径算。')
    print('%-4s %-10s %-11s %-11s %-11s %-9s %-9s'
          % ('格', 'x MB', 'out MB', '合计 MB', '我们 GB/s', '占 650', '榜首 GB/s'))
    for c in CELLS:
        r = rows[c]
        DD, NB = r['DD'], r['NB']
        # n 只在 c4 被反解出来（单批 ⇒ n=m）。其余格取"与对数自洽的下界"：
        #   n >= (块/查询)×NB（扫过的点一定存在于 x 里）；c5 因此 >= 21 280，而不是 m=5 100。
        n = max(M[c], math.ceil(r['bpq'] * NB) if r['bpq'] == r['bpq'] else 0)
        x_mb = n * DD * (2 if r['h'] else 4) / 1e6
        out_mb = M[c] * r['k'] * 16 / 1e6
        tot = x_mb + out_mb
        gbs = tot * 1e6 / OURS[c] / 1e3      # MB / µs = GB/s（1e6/1e-6 = 1e12 → /1e9 = 1e3）
        gbsb = tot * 1e6 / TBEST[c] / 1e3
        r['gm_mb'] = tot
        print('%-4s %-10.3f %-11.3f %-11.3f %-11.1f %-8.1f%% %-9.1f'
              % (c, x_mb, out_mb, tot, gbs, 100.0 * gbs * 1e9 / HBM, gbsb))

    print('\n=== T4 榜首侧反推（同一把尺）===')
    print('%-4s %-10s %-11s %-11s %-10s %-10s'
          % ('格', '榜首 µs', 'cyc/查询', 'cyc/对', 'B/cyc/核', '写满 K 槽 cyc/槽'))
    for c in CELLS:
        r = rows[c]
        cc = TBEST[c] * 1e-6 * F
        cpq = cc / (M[c] / float(CORES))
        cpp = cc / (P[c] / float(CORES)) if P[c] else float('nan')
        hbm_core = r['gm_mb'] * 1e6 / CORES / cc
        print('%-4s %-10.3f %-11.0f %-11.0f %-10.2f %-10.1f'
              % (c, TBEST[c], cpq, cpp, hbm_core, cpq / r['k']))

    print('\n=== T5 判决用的算术 ===')
    d = dict(
        c1=(19.140, 6.850), c2=(15.504, 4.673), c3=(75.600, 35.377),
        c4=(1559.979, 103.879), c5=(1010.423, 88.281), c6=(507.733, 58.321),
        c7=(29.894, 6.830), c8=(18.443, 5.013))
    print('%-4s %-8s %-9s %-9s %-9s %-9s %-9s %-9s'
          % ('格', '比值', '现分', '快20%', 'Δ均分', '快2×', 'Δ均分', '砍半 Δ'))
    tot20 = 0.0
    for c in CELLS:
        o, b = d[c]
        r = o / b
        s0 = score(r)
        s20 = score(r / 1.2)
        s2 = score(r / 2.0)
        tot20 += (s20 - s0) / 8.0
        print('%-4s %-8.2f %-9.2f %-9.2f %-+9.2f %-9.2f %-+9.2f %-+9.2f'
              % (c, r, s0, s20, (s20 - s0) / 8.0, s2, (s2 - s0) / 8.0,
                 (score(r / 2.0) - s0) / 8.0))
    print('  ⇒ 全部 8 格同快 20%% 的合计均分增益 = %+.2f' % tot20)
    print('  ⇒ 只 c4+c5+c6 快 20%% = %+.2f；只 c5 快 20%% = %+.2f；c5 砍半 = %+.2f'
          % (((score(d['c4'][0] / d['c4'][1] / 1.2) - score(d['c4'][0] / d['c4'][1])) +
              (score(d['c5'][0] / d['c5'][1] / 1.2) - score(d['c5'][0] / d['c5'][1])) +
              (score(d['c6'][0] / d['c6'][1] / 1.2) - score(d['c6'][0] / d['c6'][1]))) / 8.0,
             (score(d['c5'][0] / d['c5'][1] / 1.2) - score(d['c5'][0] / d['c5'][1])) / 8.0,
             (score(d['c5'][0] / d['c5'][1] / 2.0) - score(d['c5'][0] / d['c5'][1])) / 8.0))

    # 情景：d² 地板保留，非 d² 开销砍掉 70 %（这是"完美实现现算法"的可执行版本）
    print('\n=== T5b 情景：d² 地板保留 + 非 d² 开销砍 70 % ===')
    FIXED_US = {'c3': 29.0, 'c4': 0.0, 'c5': 0.0, 'c6': 0.0}  # 只有 c3 有可辨认的固定项（入口 15 + 造表 14）[推断]
    FLOOR = {'c3': 462.0, 'c4': 462.0, 'c5': 742.0, 'c6': 116.0}   # d² 的 UB 带宽地板 cyc/对
    tot = 0.0
    print('  %-3s %9s %9s %9s %9s %8s %8s' %
          ('格', 'cyc/对', '现 µs', '新 µs', '降幅', '现分', 'Δ均分'))
    for c in ['c3', 'c4', 'c5', 'c6']:
        o, b = d[c]
        fl = FLOOR[c]
        cpp = rows[c]['cpp'] if c != 'c3' else 1301.0
        new_cpp = fl + (cpp - fl) * 0.30
        if c == 'c3':   # 固定项不随对价变
            new = FIXED_US[c] + (o - FIXED_US[c]) * (new_cpp / cpp)
        else:
            new = o * (new_cpp / cpp)
        s0, s1 = score(o / b), score(new / b)
        tot += (s1 - s0) / 8.0
        print('  %-3s %9.0f %9.1f %9.1f %8.1f%% %8.2f %+8.2f'
              % (c, cpp, o, new, 100.0 * (1 - new / o), s0, (s1 - s0) / 8.0))
    print('  ⇒ c3+c4+c5+c6 合计 Δ均分 = %+.2f（这是"非 d² 全砍七成"的全部收入）' % tot)
    ones = {}
    for c in ['c3', 'c4', 'c5', 'c6']:
        o, b = d[c]
        fl = FLOOR[c]
        cpp = rows[c]['cpp'] if c != 'c3' else 1301.0
        new = (FIXED_US[c] + (o - FIXED_US[c]) * ((fl + (cpp - fl) * 0.3) / cpp)) if c == 'c3' \
            else o * ((fl + (cpp - fl) * 0.3) / cpp)
        ones[c] = (score(new / b) - score(o / b)) / 8.0
    print('  只 c5 一格：%+.2f（T6 的上限 = 非 d² 全砍 ⇒ %+.2f）' % (ones['c5'], 0.490))

    # c5 的天花板：d2 单独跑满 UB 峰值需要多少周期
    r5 = rows['c5']
    d2_kb = planes_d2(3, 2048)
    d2_cyc = d2_kb * 1024 / UB_PEAK
    print('\n=== T6 c5 的物理天花板 ===')
    print('  d2 链 %d 平面 = %.0f KB/对 ÷ 232 B/cyc = %.0f cyc/对（纯 d2、零开销、零命令间隙）'
          % (nplanes(3), d2_kb, d2_cyc))
    print('  实测 cyc/对 = %.0f ⇒ 即使把 d2 以外的 %.0f cyc 全部消掉，也只到 %.2f×'
          % (r5['cpp'], r5['cpp'] - d2_cyc, r5['cpp'] / d2_cyc))
    print('  ⇒ c5 从 %.0f µs 降到 %.0f µs，分 %.2f → %.2f（Δ均分 %+.2f）'
          % (OURS['c5'], OURS['c5'] / (r5['cpp'] / d2_cyc), score(1010.423 / 88.281),
             score(1010.423 / 88.281 / (r5['cpp'] / d2_cyc)),
             (score(1010.423 / 88.281 / (r5['cpp'] / d2_cyc)) - score(1010.423 / 88.281)) / 8.0))
    # 自检：榜首的 HBM 占用不得超过 100%
    over = [(c, 100.0 * (rows[c]['gm_mb'] * 1e6 / TBEST[c] / 1e3) * 1e9 / HBM) for c in CELLS]
    print('\n=== 自检：榜首 HBM 占用 [UNVERIFIED，m 的 ±3%% 会线性传导] ===')
    for c, pct in over:
        flag = 'OK' if pct <= 100 else '**超 100% ⇒ m 或 n 高估**'
        print('  %-3s %5.1f%%  %s' % (c, pct, flag))
    return 0


if __name__ == '__main__':
    sys.exit(main())
