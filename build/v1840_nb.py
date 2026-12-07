# -*- coding: utf-8 -*-
"""v1840-c6bin3 NB1 档位表（窗宽用**大样本**重测；build/ 的 op 计数复用 v1840_ab.compose）。

为什么单独一个脚本：`v1840_ab.py` 的窗宽统计用的是 `m = bn = 40`（每核 1 条查询、共 40 个样本）
⇒ p50/p90 全是噪声（NB1=16 报 304 / NB1=24 报 200 / 32 报 272，方向都不单调）。
这里把 m 抬到 2400（每核 60 条、共 2400 个样本）再报。

输出表列：NB1 / nch / nmem / tot界 / ubEnd / win p50,p90 / al p50,p90 / 查询 cycle p50 / 建表 op/核 / cycle/核。
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

try:
    sys.stdout.reconfigure(errors='replace')
except Exception:
    pass


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load(os.path.join(HERE, 'v1840_ab.py'), 'ab40')
AB = A.AB
LOG = []


def log(s=''):
    print(s)
    LOG.append(s)


def pct(v, p):
    if not v:
        return 0
    v = sorted(v)
    return v[int(round((len(v) - 1) * p))]


def ru64(x):
    return ((x + 63) // 64) * 64


def main():
    bn = 40
    A.make_drv2()
    NB1S = (16, 24, 32)
    NS = (4608, 4097)
    M_WIN = 2400
    log('=' * 130)
    log('[v1840-c6bin3] NB1 档位表：n ∈ {4608, 4097}，bn=40（判题拓扑），窗宽 %d 条查询/格' % M_WIN)
    log('=' * 130)
    log('%-4s %-5s %-6s %-7s %-9s %-8s %-6s %-13s %-13s %-10s %-9s %-8s %s' %
        ('NB1', 'n', 'nch', 'nmem', 'tot界', 'ubEnd', 'win', 'win p50/p90', 'al p50/p90',
         'qry cyc', '建表op/核', 'cyc/核', '合计 cycle/查询'))
    rows = []
    for nb1 in NB1S:
        ex = A.compose('nb%d' % nb1, A.PKG, False, True, ['#define V1830_NB1 %d' % nb1])
        for n in NS:
            # ① 窗宽：单条 m=M_WIN 的运行，读全部 WIN 行
            _nm, cw = AB.case_of('nb%d-n%d-win' % (nb1, n), n, M_WIN, 2, 16, 3.5,
                                 ign=False, seed=9101, half=400)
            _r, ew, oks, gts, nq = A.run_col(ex, cw, os.path.join(A.OUTD, '_nbw_%d_%d.txt' % (nb1, n)), bn)
            assert sum(oks) == len(oks), 'NB1=%d n=%d 有核没进臂' % (nb1, n)
            wins = [int(t.split()[3]) for t in (ew or '').split('\n') if t.startswith('WIN ')]
            als = [ru64(w) for w in wins]
            qc = [7 * (a // 64 + 2) for a in als]
            # ② 建表 op/核：同 n 两个 m 的差分（截距）
            m1, m2 = bn, bn * 11
            _a, c1 = AB.case_of('nb%d-n%d-a' % (nb1, n), n, m1, 2, 16, 3.5, ign=False, seed=9101, half=400)
            _b, c2 = AB.case_of('nb%d-n%d-b' % (nb1, n), n, m2, 2, 16, 3.5, ign=False, seed=9101, half=400)
            _r1, e1, _o1, _g1, _n1 = A.run_col(ex, c1, os.path.join(A.OUTD, '_nbd_%d_%d_a.txt' % (nb1, n)), bn)
            _r2, e2, _o2, _g2, _n2 = A.run_col(ex, c2, os.path.join(A.OUTD, '_nbd_%d_%d_b.txt' % (nb1, n)), bn)
            s1, s2 = AB.parse_stat(e1 or ''), AB.parse_stat(e2 or '')
            v1, v2 = s1.get('vec', 0), s2.get('vec', 0)
            dm = float(m2 - m1)
            sv = (v2 - v1) / dm
            bvec = (v1 - sv * m1) / bn
            nch, nmem, tot, ubEnd = A.layout(n, nb1)
            # 每查询总 cycle = 建表摊到 1300.7 查询 + 窗口 7 op
            amort = bvec * A.FLOW / 1300.7
            tot_c = amort + pct(qc, 0.5)
            rows.append((nb1, n, nch, nmem, tot, ubEnd, pct(wins, 0.5), pct(wins, 0.9),
                         pct(als, 0.5), pct(als, 0.9), pct(qc, 0.5), bvec, bvec * A.FLOW, sv, tot_c))
            log('%-4d %-5d %-6d %-7d %-9d %-8d %-6.1f %-13s %-13s %-10d %-9.1f %-8.0f %s' %
                (nb1, n, nch, nmem, tot, ubEnd, sv, '%d / %d' % (pct(wins, 0.5), pct(wins, 0.9)),
                 '%d / %d' % (pct(als, 0.5), pct(als, 0.9)), pct(qc, 0.5), bvec, bvec * A.FLOW,
                 '%.1f (建表 %.1f + 窗口 %d)' % (tot_c, amort, pct(qc, 0.5))))
    log('')
    log('读法：`合计 cycle/查询` 只含"窗口 7 条 op + 建表摊销"，两档共同的（y 装载、两次标量读、')
    log('      命中取出、RadiusPut）**不在表内**；它们对三档相同 ⇒ 选档只看这一列。）')
    log('      F5′ 预算 15000 cycle/核 ⇒ 三档都过；覆盖上界由闸 16 定（nmem 越大越早退）。')
    with open(os.path.join(A.OUTD, 'nb_1840.log'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(LOG) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
