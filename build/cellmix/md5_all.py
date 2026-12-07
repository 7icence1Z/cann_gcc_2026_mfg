# -*- coding: utf-8 -*-
"""cellmix 第三步：md5 全表 + 同字节组（完整）。只读。"""
import hashlib, io, json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
OUT = os.path.join(ROOT, 'build', 'cellmix')
rows = json.load(io.open(os.path.join(OUT, 'shots_full.json'), encoding='utf-8'))

base = os.path.join(ROOT, 'ops', 'radius')
md5, nbytes = {}, {}
for d in sorted(os.listdir(base)):
    kp = os.path.join(base, d, 'op_kernel', 'radius.cpp')
    if os.path.isfile(kp):
        b = open(kp, 'rb').read()
        md5[d] = hashlib.md5(b).hexdigest().upper()
        nbytes[d] = len(b)

for r in rows:
    r['md5'] = md5.get(r['var'])
    r['kb'] = nbytes.get(r['var'])

print('=== 全部 250 炮：编号/时间/包/是否8of8/md5/8格 ===')
for k, r in enumerate(rows, 1):
    print('%3d %s %-24s %s %s %6s | %s' % (
        k, r['ts'][5:16], r['var'], 'Y' if r['allpass'] else 'N',
        (r['md5'] or '--------')[:8], ('' if r['kb'] is None else str(r['kb'])),
        ' '.join('  ---  ' if x is None else '%8.2f' % x for x in r['t'])))

groups = {}
for r in rows:
    if r['md5']:
        groups.setdefault(r['md5'], []).append(r)
print('\n=== 同 md5 组（≥2 炮，即同一份内核源码） ===')
for h, g in sorted(groups.items(), key=lambda kv: -len(kv[1])):
    if len(g) < 2:
        continue
    print('\n[%s] %d 炮  (%d B)' % (h[:8], len(g), g[0]['kb']))
    for r in g:
        print('   %s %-24s %s 8/8=%s | %s' % (r['ts'][5:16], r['var'], r['sid'][:8],
                                              'Y' if r['allpass'] else 'N',
                                              ' '.join('  ---  ' if x is None else '%8.2f' % x for x in r['t'])))
print('\n组数(≥2) =', sum(1 for g in groups.values() if len(g) > 1),
      ' 有 md5 的炮 =', sum(1 for r in rows if r['md5']), '/', len(rows))
json.dump(rows, io.open(os.path.join(OUT, 'shots_full3.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
