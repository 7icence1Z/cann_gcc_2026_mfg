# -*- coding: utf-8 -*-
"""把 anatomy.py 的逐阶段执行面计数折成 cycle，并与判题实测 µs 对账。

价格律（`OPLAW.md` §2，全部 `[MODEL]`，但有真机校准来源）：
  向量 op（A/B 混合 θ=0.856）= 0.856·(73+0.036L) + 0.144·(14.6+0.036L) = 64.6 + 0.036·L
  PipeBarrier<PIPE_V>          = 1.04
  GM->UB 发射（MTE2 launch）    = 30 每次
  UB 标量 GetValue/SetValue    = 7.4 每次
  GM 标量读（GlobalTensor::GetValue）= 73 每次
  GM 标量写                    = 20 每次（本脚本不计，解剖表里没有该列——kernel 侧单独数）
  V<->S flag 切换              = 73 每次（SetFlag+WaitFlag 计一对）

lane 项 0.036·L 无法逐 op 量（shim 只数次数不数 lane）⇒ 给**区间**：
  下界 L=64、上界 L=2048（`pcap`），主表只算 `64.6·N` 的硬项，区间单独列。
"""
import io
import re
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
LOG = ROOT + r'\build\v2227_arch\_anatomy.log'
CN = ['vec', 'bar', 'dc', 'dcc', 'ubR', 'ubW', 'gmR', 'gath',
      'cmp', 'gmsk', 'cvi', 'sf', 'wait', 's32', 'mrg', 'mrgP']
RNAME = {0: 'R0 入口+参数(baseline)', 1: 'R1 阶段1 bbox+建格',
         2: 'R2 阶段2 点/查询直方图', 3: 'R3 阶段3 直方图归约+格表',
         4: 'R4 阶段4 点重排+查询重排', 5: 'R5 阶段5 装池/距离/掩码/压实/行',
         6: 'R6 阶段6 cnt->out0 行写'}
# 判题机实测（v2220-harvest-pack，[REAL PLATFORM]）
REAL_US = {(16385, 25600, 2, 0): 415.373, (57344, 5120, 3, 0): 196.124}
NS_PER_CYC = 1.0 / 1.8  # 1.8 GHz


def parse(path):
    runs, cur = [], None
    if not io.open(path, encoding='utf-8').read().strip():
        return runs
    for line in io.open(path, encoding='utf-8'):
        line = line.rstrip('\n')
        if line.startswith('META '):
            cur = {'meta': dict(re.findall(r'(\w+)=(-?\d+)', line[5:])), 'sc': {}, 'reg': {}}
            runs.append(cur)
        elif line.startswith('SC ') and cur is not None:
            cur['sc'] = dict(re.findall(r'(\w+)=(-?\d+)', line[3:]))
        elif re.match(r'R\d ', line) and cur is not None:
            p = line.split()
            cur['reg'][int(p[0][1:])] = [int(x) for x in p[1:]]
    return runs


def price(run):
    m = int(run['meta']['m'])
    rows, tot = [], 0.0
    for r in sorted(run['reg']):
        v = run['reg'][r]
        d = dict(zip(CN, v))
        cyc = 64.6 * d['vec'] + 1.04 * d['bar'] + 30.0 * d['dcc'] \
            + 7.4 * (d['ubR'] + d['ubW']) + 73.0 * d['gmR'] + 73.0 * (d['sf'] + d['wait']) / 2.0
        lo = cyc + 0.036 * 64 * d['vec']
        hi = cyc + 0.036 * 2048 * d['vec']
        rows.append((r, d, cyc, lo, hi))
        tot += cyc
    return m, rows, tot, sum(x[2] for x in rows), sum(x[4] for x in rows)


def main():
    runs = parse(LOG)
    if not runs:
        print('日志为空/不存在: %s' % LOG)
        return 1
    byname = {}
    for run in runs:
        nm = None
        # 用 (n,m,D,f16,bn) 反推名字
        mm = run['meta']
        byname.setdefault((int(mm['n']), int(mm['m']), int(mm['D']), int(mm.get('f16', 0))), run)
    print('=' * 132)
    print('[v2227 anatomy] 逐阶段执行面（40 核合计）× 价格律对账  —— 单位 cq = cycle/查询（= 总 cycle / m）')
    print('=' * 132)
    for key in sorted(byname):
        run = byname[key]
        m = int(run['meta']['m'])
        n = int(run['meta']['n'])
        D = int(run['meta']['D'])
        f16 = int(run.get('meta', {}).get('f16', 0))
        sc = run['sc']
        _, rows, tot, _, _ = price(run)
        print()
        print('---- n=%d m=%d D=%d f16=%d ----' % (n, m, D, f16))
        print('  网格 gx=%s gy=%s gz=%s S=%s | 本核格区间 cB=%s..cE=%s 实处理格=%s | 本核查询 Σqn=%s'
              % (sc.get('gx'), sc.get('gy'), sc.get('gz'), sc.get('S'), sc.get('cB'), sc.get('cE'),
                 sc.get('cells'), sc.get('qn')))
        print('  候选池 Σused=%s (nused=%s, 均值 %.1f, 最大 %s) | 批数=%s Σal=%s max_al=%s'
              % (sc.get('sum_used'), sc.get('nused'),
                 (float(sc.get('sum_used', 0)) / max(1, int(sc.get('nused', 1)))),
                 sc.get('max_used'), sc.get('batches'), sc.get('sum_al'), sc.get('max_al')))
        print('  批内 nb: Σnb=%s (nw=%s, 均值 %.2f) | Σw=%s max_w=%s'
              % (sc.get('sum_nb'), sc.get('nw'),
                 (float(sc.get('sum_nb', 0)) / max(1, int(sc.get('nw', 1)))), sc.get('sum_w'), sc.get('max_w')))
        print('  %-30s %8s %8s %8s %8s %10s %10s %8s' %
              ('阶段', 'vec', 'bar', 'dcc', 'ubR+ubW', 'cycle', 'cq', '占比'))
        for r, d, cyc, lo, hi in rows:
            print('  %-30s %8d %8d %8d %8d %10.0f %10.1f %7.1f%%' %
                  (RNAME.get(r, 'R%d' % r), d['vec'], d['bar'], d['dcc'],
                   d['ubR'] + d['ubW'], cyc, cyc / m, 100.0 * cyc / tot))
        print('  %-30s %8s %8s %8s %8s %10.0f %10.1f' % ('合计', '', '', '', '', tot, tot / m))
        cyc = tot
        us = cyc / 40.0 * NS_PER_CYC / 1000.0   # cyc 是 40 核合计 ⇒ 每核 cyc/40，再 × ns/cycle ⇒ µs
        real = REAL_US.get((n, m, D, f16))
        print('  [MODEL] 折算总时间 = %.1f µs (40 核，每核 %d 条查询)' % (us, m // 40))
        if real:
            print('  [REAL ] 判题实测     = %.1f µs   ⇒ 模型/实测 = %.2f×' % (real, us / real))
        # 按 class 汇总
        agg = {k: sum(x[1][k] for x in rows) for k in CN}
        print('  class 合计: ' + '  '.join('%s=%d' % (k, agg[k]) for k in
              ['vec', 'bar', 'dcc', 'dc', 'ubR', 'ubW', 'gmR', 'gath', 'cmp', 'gmsk', 's32', 'mrg', 'sf', 'wait']))
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
