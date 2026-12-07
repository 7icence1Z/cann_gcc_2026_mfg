# -*- coding: utf-8 -*-
"""build/cb01/perhit/score.py —— 「每命中索引解析」的两端分数账（两端各算一遍再相减）。

输入全部是**别人已经量过的**：机身 cycle/查询（`qvs` 闭合值）、判题 µs（v940 读数）、`tbest`。
本脚本只做两件事：① 把 cycle 换成 µs（1.803 GHz 主频、B=40 核、每核 ⌈m/B⌉ 条查询）；
② 按 `score = 100/(1+ln(t/tbest)/ln1.5)` 在**改动前后各算一次**再相减（不是斜率×跨度）。

用法：python -B build\\cb01\\perhit\\score.py
"""
import math
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')

LN15 = 0.4054651081081644
GHZ = 1.803e9
B = 40
CASES = {
    #            m       body0  µs0       tbest
    'c4': dict(m=25757, body=1635.0, us=584.988, tb=85.356),
    'c5': dict(m=5148,  body=3726.0, us=266.638, tb=67.390),
}
# 实测执行次数（build/cb01/perhit/ph.py，判题同形 fixture，未改内核一个字节）
MEAS = {'c4': dict(nit=36.86, calls=1.00), 'c5': dict(nit=37.84, calls=2.00)}
# 标准单价（qvs / FACTS §22.4）
P_UB = 8.5      # UB 标量 GetValue 一次
P_ST = 0.53     # GM 标量存一次
K = 64


def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)


def us_of(case, body):
    c = CASES[case]
    return body * c['m'] / (B * GHZ) * 1e6


def row(case):
    m = CASES[case]['m']
    return m / float(B)


def chain(case, vec_ops_per_call=0, p_op=0.0, dma_per_call=0, p_dma=55.0):
    """一项改动的 cycle/查询（正 = 变慢）。"""
    n = MEAS[case]['nit']
    q = MEAS[case]['calls']
    reads = n * P_UB
    stores = 2.0 * n * P_ST
    tail = 2.0 * (K - n) * P_ST
    return dict(reads=reads, stores=stores, tail=tail, all=reads + stores + tail,
                vec=vec_ops_per_call * q * p_op + dma_per_call * q * p_dma)


def show(case, scenarios):
    c = CASES[case]
    s0 = score(c['us'], c['tb'])
    print('  %s：m=%d 机身 %.1f cycle/查询 ⇒ %.3f µs（实测 %.3f）；tbest %.3f µs ⇒ 基线 %.2f 分'
          % (case, c['m'], c['body'], us_of(case, c['body']), c['us'], c['tb'], s0))
    # 自检：−35.3% / −23.4% 是否正好 +0.5 均分（FACTS §0.2 的表）
    for pct, name in ((0.353, '−35.3%'), (0.234, '−23.4%')):
        t = c['us'] * (1 - pct)
        print('     自检 %s ⇒ %.2f µs ⇒ %.2f 分（Δ均分 %+.3f）'
              % (name, t, score(t, c['tb']), (score(t, c['tb']) - s0) / 8.0))
    print('     %-44s %10s %10s %8s %8s' % ('场景', '机身', 'µs', '分', 'Δ均分'))
    out = {}
    for key, label, dbody in scenarios:
        body = c['body'] + dbody
        t = us_of(case, body)
        sc = score(t, c['tb'])
        print('     %-44s %10.1f %10.2f %8.2f %+8.3f'
              % (label, body, t, sc, (sc - s0) / 8.0))
        out[key] = (sc - s0) / 8.0
    return out


def main():
    print('== perhit：两端各算一遍分（1.803 GHz、B=40，机身 cycle→µs；不许拿斜率乘跨度）==\n')
    res = {}
    for case in ('c4', 'c5'):
        ch = chain(case)
        n = MEAS[case]['nit']
        veg = ch['vec']
        q = MEAS[case]['calls']
        scen = [
            ('s1', '① 只删每命中 UB 读（%.2f×8.5）' % n, -ch['reads']),
            ('s2', '② ①+2 次 GM 存（%.2f×2×0.53）' % n, -(ch['reads'] + ch['stores'])),
            ('s3', '③ 整条行写链（含空槽 (−1,−1) 填充）免费消失', -ch['all']),
            ('s4', '④ 向量换行写：op 价 73（@2028 分界以下）', -ch['all'] + 4 * q * 73 + 2 * q * 55),
            ('s5', '⑤ 向量换行写：op 价 115（v886 实测/op 反解）', -ch['all'] + 4 * q * 115 + 2 * q * 55),
            ('s6', '⑥ 向量换行写：op 价 190（OPLAW 律 2 上界）', -ch['all'] + 4 * q * 190 + 2 * q * 55),
        ]
        print('  ── %s（实测每命中读 %.2f 次/查询，Exact 调用 %.2f 次/查询）──' % (case, n, MEAS[case]['calls']))
        res[case] = show(case, scen)
        print('')
    print('  ══ 均分（两格相加 / 8）══')
    for k in res['c4']:
        tot = res['c4'][k] + res['c5'][k]
        print('     %-44s c4 %+8.3f + c5 %+8.3f = 均分 %+8.3f %s'
              % (k, res['c4'][k], res['c5'][k], tot, '≥+0.5 ★' if tot >= 0.5 else '<+0.5'))

    print('\n  ══ 与 u.ys（qprefetch：c4 −443、c5 −763.5 cycle/查询）叠加 ══')
    ys = {'c4': -443.0, 'c5': -763.5}
    print('     %-40s %10s %10s %8s' % ('场景', 'c4 均分', 'c5 均分', '合计'))
    # 基线
    b0 = {c: score(CASES[c]['us'], CASES[c]['tb']) for c in ('c4', 'c5')}
    for label, add in (('基线', None), ('u.ys 单独', 'ys'), ('u.ys + ①只删读', 'ys1'),
                       ('u.ys + ③整链免费消失', 'ys3'), ('u.ys + ⑤向量换行写(115)', 'ys5')):
        tot = 0.0
        cells = {}
        for case in ('c4', 'c5'):
            ch = chain(case)
            q = MEAS[case]['calls']
            body = CASES[case]['body']
            if add in ('ys', 'ys1', 'ys3', 'ys5'):
                body += ys[case]
            if add == 'ys1':
                body -= ch['reads']
            elif add == 'ys3':
                body -= ch['all']
            elif add == 'ys5':
                body += -ch['all'] + 4 * q * 115 + 2 * q * 55
            sc = score(us_of(case, body), CASES[case]['tb'])
            cells[case] = (sc - b0[case]) / 8.0
            tot += cells[case]
        print('     %-40s %+10.3f %+10.3f %+8.3f' % (label, cells['c4'], cells['c5'], tot))
    print('\n  ══ 临界单价：向量换行写要赢，每命中得多贵？（净 = 向量 − 标量，<0 才算赢）══')
    print('     %-8s %10s %10s %10s %10s' % ('每命中', 'c4 净 cycle', 'c5 净 cycle', 'c4 Δ均分', 'c5 Δ均分'))
    for p in (0.51, 8.5, 9.1, 12.0, 15.5, 20.0, 30.0):
        cells, tot = {}, 0.0
        for case in ('c4', 'c5'):
            n = MEAS[case]['nit']
            q = MEAS[case]['calls']
            vec = 4 * q * 73 + 2 * q * 55
            scalar = n * p + 2 * n * P_ST + 2 * (K - n) * P_ST
            net = vec - scalar
            body = CASES[case]['body']
            sc0 = score(us_of(case, body), CASES[case]['tb'])
            sc1 = score(us_of(case, body + net), CASES[case]['tb'])
            cells[case] = (sc1 - sc0) / 8.0
            tot += cells[case]
        pn = '∞（免费删）' if p > 1e8 else ('%.2f' % p)
        print('     %-8s %+10.1f %+10.1f %+10.3f %+10.3f'
              % (pn, 4 * 73 + 110 - (MEAS['c4']['nit'] * p + 2 * MEAS['c4']['nit'] * P_ST + 2 * (K - MEAS['c4']['nit']) * P_ST),
                 4 * 2 * 73 + 2 * 2 * 55 - (MEAS['c5']['nit'] * p + 2 * MEAS['c5']['nit'] * P_ST + 2 * (K - MEAS['c5']['nit']) * P_ST),
                 cells['c4'], cells['c5']))
    print('     临界：c4 p* = (4·73+110 − 2k·0.53)/h = (402−67.8)/36.86 = %.2f cycle/命中' % ((402 - 67.8) / 36.86))
    print('           c5 p* = (804−67.8)/37.84 = %.2f cycle/命中（2 包 ⇒ 8 op + 4 DMA）' % ((804 - 67.8) / 37.84))

    print('\n  ══ 何时才值：机身越薄，同一份 381/389 cycle 越值钱（免费删的口径）══')
    print('     %-24s %10s %10s %10s' % ('机身倍率（c4/c5 同乘）', 'c4 µs', 'c5 µs', '免费删 Δ均分'))
    for f in (1.00, 0.75, 0.73, 0.60, 0.50, 0.40):
        tot = 0.0
        b4 = CASES['c4']['body'] * f
        b5 = CASES['c5']['body'] * f
        for case, body in (('c4', b4), ('c5', b5)):
            ch = chain(case)
            sc0 = score(us_of(case, body), CASES[case]['tb'])
            sc1 = score(us_of(case, body - ch['all']), CASES[case]['tb'])
            tot += (sc1 - sc0) / 8.0
        print('     %-24s %10.2f %10.2f %+10.3f' % ('%.2f×' % f, us_of('c4', b4), us_of('c5', b5), tot))
    return 0


if __name__ == '__main__':
    sys.exit(main())
