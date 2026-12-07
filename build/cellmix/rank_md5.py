# -*- coding: utf-8 -*-
"""cellmix 第二步：分档最优 + 内核 md5 分组（同字节对 = 纯噪声对照）。只读。"""
import hashlib, io, json, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
OUT = os.path.join(ROOT, 'build', 'cellmix')
rows = json.load(io.open(os.path.join(OUT, 'shots_full.json'), encoding='utf-8'))
names = ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7', 'c8']

# ---- 内核 md5（按包目录名索引，取前 8 个字符的 variant 前缀匹配） ----
md5 = {}
base = os.path.join(ROOT, 'ops', 'radius')
for d in sorted(os.listdir(base)):
    kp = os.path.join(base, d, 'op_kernel', 'radius.cpp')
    if os.path.isfile(kp):
        md5[d] = hashlib.md5(open(kp, 'rb').read()).hexdigest().upper()
# 也扫 build/_v549ab 之类的私有树（部分包只在那里）
for extra in ('_v549ab', '_v549ab/v550nb', '_v549ab/f2ret', '_v549ab/f2ret2'):
    kp = os.path.join(ROOT, 'build', extra, 'op_kernel', 'radius.cpp')
    if os.path.isfile(kp):
        md5['build/' + extra] = hashlib.md5(open(kp, 'rb').read()).hexdigest().upper()

def var_md5(v):
    """精确目录名优先，其次前缀（v373b-refire → v373-ntab? 不做猜测：只报精确命中与同 md5 组）"""
    if v in md5:
        return md5[v], v
    return None, None

for r in rows:
    r['md5'], r['md5src'] = var_md5(r['var'])

# 同 md5 组（组内 ≥2 炮 = 同一份源码，纯噪声）
groups = {}
for r in rows:
    if r['md5']:
        groups.setdefault(r['md5'], []).append(r)

print('=== 有效实现（8/8 Pass）逐格 top5 ===')
for ci, nm in enumerate(names):
    cand = [(r['t'][ci], r) for r in rows if r['t'][ci] is not None and r['allpass']]
    cand.sort(key=lambda x: x[0])
    print('--- %s (%d 炮候选) ---' % (nm, len(cand)))
    for v, r in cand[:5]:
        print('  %9.3f  %-22s %s  line%-4d md5=%s' % (v, r['var'], r['ts'][:16], r['line'], (r['md5'] or '-')[:8]))

print('\n=== 该格本身 Pass（prec=1, 不看整表）逐格 top5 ===')
for ci, nm in enumerate(names):
    cand = [(r['t'][ci], r) for r in rows if r['t'][ci] is not None and r['st'][ci] == 'Pass']
    cand.sort(key=lambda x: x[0])
    print('--- %s (%d 炮候选) ---' % (nm, len(cand)))
    for v, r in cand[:5]:
        print('  %9.3f  %-22s %s  %s  line%-4d' % (v, r['var'], r['ts'][:16], 'Y' if r['allpass'] else 'N', r['line']))

print('\n=== 同 md5 组（≥2 炮） ===')
cnt = 0
for h, g in groups.items():
    if len(g) > 1:
        cnt += 1
        print('md5 %s  [%s]' % (h[:8], g[0]['md5src']))
        for r in g:
            print('    %s %-24s %s  8/8=%s  ' % (r['ts'][:16], r['var'], r['sid'],
                                                 'Y' if r['allpass'] else 'N') +
                  ' '.join('%s' % ('-' if x is None else '%.2f' % x) for x in r['t']))
print('同字节组数 =', cnt)

json.dump(rows, io.open(os.path.join(OUT, 'shots_full2.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
