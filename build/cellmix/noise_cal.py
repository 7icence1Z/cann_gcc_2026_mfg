# -*- coding: utf-8 -*-
"""cellmix 第四步：逐格时序（只看 8/8 Pass 炮）+ 同字节族噪声标定。只读。"""
import io, json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
OUT = r'D:\cann_gcc_2026_mfg\build\cellmix'
rows = json.load(io.open(os.path.join(OUT, 'shots_full3.json'), encoding='utf-8'))
names = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']

print('=== 同字节族 md5=578A5F72（v511 内核源码，6 炮）===')
fam = [r for r in rows if (r['md5'] or '') .startswith('578A5F72')]
for r in fam:
    print('  %s %-18s %s | %s' % (r['ts'][5:16], r['var'], '8/8=Y' if r['allpass'] else '8/8=N',
                                  ' '.join('  ---  ' if x is None else '%8.2f' % x for x in r['t'])))
clean = [r for r in fam if r['var'] in ('v511-f2cast', 'v535-slots', 'v536-mruler', 'v537-whyprobe')]
print('\n--- 干净四炮（v511/v535/v536/v537，同一份内核字节，host spin 从未生效）逐格极差 ---')
for ci, nm in enumerate(names):
    v = [r['t'][ci] for r in clean if r['t'][ci] is not None]
    print('  %s: n=%d  min %.3f  max %.3f  spread %.3f (%.2f%%)  值=%s'
          % (nm, len(v), min(v), max(v), max(v) - min(v), 100.0 * (max(v) - min(v)) / min(v),
             '/'.join('%.2f' % x for x in v)))

print('\n=== 逐格时序（8/8 Pass 的 %d 炮；按期号） ===' % sum(1 for r in rows if r['allpass']))
print('%3s %-11s %-22s | %8s %8s %8s %8s %8s %8s %8s %8s' % ('#', 'time', 'variant', *names))
for k, r in enumerate([r for r in rows if r['allpass']], 1):
    print('%3d %-11s %-22s | %s' % (k, r['ts'][5:16], r['var'],
                                    ' '.join('   ---  ' if x is None else '%8.2f' % x for x in r['t'])))

print('\n=== 每个 µs 格（c1/c2/c7/c8）在 8/8 炮里的分布 ===')
for ci in (0, 1, 6, 7):
    v = sorted(r['t'][ci] for r in rows if r['allpass'] and r['t'][ci] is not None)
    n = len(v)
    print(' %s: n=%d min %.2f p10 %.2f 中位 %.2f p90 %.2f max %.2f'
          % (names[ci], n, v[0], v[int(0.1 * n)], v[n // 2], v[int(0.9 * n)], v[-1]))
