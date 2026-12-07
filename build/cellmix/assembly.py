# -*- coding: utf-8 -*-
"""cellmix 第五步：用 live tbest 给所有 8/8 炮重算均分并排序；再算拼装均分。只读。"""
import io, json, math, os, sys
sys.stdout.reconfigure(encoding='utf-8')
OUT = r'D:\cann_gcc_2026_mfg\build\cellmix'
rows = json.load(io.open(os.path.join(OUT, 'shots_full3.json'), encoding='utf-8'))
LN15 = math.log(1.5)
TB = [5.313, 4.603, 35.377, 99.879, 72.102, 58.321, 5.647, 4.660]   # live（用户给定）
TB_OLD = [5.313, 4.603, 35.377, 101.499, 73.303, 58.321, 5.647, 4.860]  # v537/v563 NOTES 里的那版

def sc(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / LN15)

def avg(ts, tb=TB):
    s = [sc(t, tb[i]) for i, t in enumerate(ts) if t]
    return sum(s) / len(s)

print('=== 全部 8/8 Pass 炮按 live tbest 重算均分（前 25） ===')
rank = sorted([r for r in rows if r['allpass']], key=lambda r: -avg(r['t']))
for k, r in enumerate(rank[:25], 1):
    print('%2d  %6.2f  %-22s %s  %s' % (k, avg(r['t']), r['var'], r['ts'][:16],
                                        ' '.join('%.2f' % x for x in r['t'])))
print('\n--- 关键包的两种 tbest 口径 ---')
for name in ('v511-f2cast', 'v535-slots', 'v536-mruler', 'v532', 'v533-fillmeter',
             'v545-segvec2', 'v547-brutevec', 'v550-seghalf', 'v464-burstgrid',
             'v501-thin', 'v392-uballfast', 'v373-ntab', 'v536-mruler'):
    for r in rows:
        if r['var'] == name and r['allpass']:
            print('%-18s %s  live=%.2f  old_tbest=%.2f' % (name, r['ts'][:16], avg(r['t']), avg(r['t'], TB_OLD)))
            break

print('\n=== 拼装均分（逐格历史最优，8/8 Pass 口径） ===')
best = []
for ci in range(8):
    cand = [(r['t'][ci], r) for r in rows if r['allpass'] and r['t'][ci]]
    cand.sort(key=lambda x: x[0])
    best.append(cand[0])
for ci in range(8):
    t, r = best[ci]
    print(' c%d  %9.3f  %-20s %s  t/tbest=%.2f  score=%.2f' %
          (ci + 1, t, r['var'], r['ts'][:10], t / TB[ci], sc(t, TB[ci])))
ts = [b[0] for b in best]
print(' 拼装均分（8/8 历史最优）= %.2f' % avg(ts))

print('\n=== 拼装均分（含未 8/8 的探针/WA 炮，逐格 Passage 口径）——仅供参考，不可达 ===')
bestp = []
for ci in range(8):
    cand = [(r['t'][ci], r) for r in rows if r['st'][ci] == 'Pass' and r['t'][ci]]
    cand.sort(key=lambda x: x[0])
    bestp.append(cand[0])
for ci in range(8):
    t, r = bestp[ci]
    print(' c%d  %9.3f  %-20s %s  8/8=%s  score=%.2f' %
          (ci + 1, t, r['var'], r['ts'][:10], 'Y' if r['allpass'] else 'N', sc(t, TB[ci])))
print(' 拼装均分（全历史逐格最小）= %.2f' % avg([b[0] for b in bestp]))

print('\n=== 去抽签拼装（每格取"同一份内核多炮中位"或该格族中位） ===')
# v511 族干净四炮的中位
fam = [r for r in rows if (r['md5'] or '').startswith('578A5F72')
       and r['var'] in ('v511-f2cast', 'v535-slots', 'v536-mruler', 'v537-whyprobe')]
med = []
for ci in range(8):
    v = sorted(r['t'][ci] for r in fam if r['t'][ci])
    med.append(v[len(v) // 2])
print(' 族中位 =', ['%.3f' % x for x in med], ' 均分 = %.2f' % avg(med))
for ci in range(8):
    print(' c%d  %9.3f  score=%.2f' % (ci + 1, med[ci], sc(med[ci], TB[ci])))
