# -*- coding: utf-8 -*-
"""扫描 refs/算子库_JSONL数据集 里所有源码，统计未验证原语的出现情况。
输出：每个原语 -> 哪些 operator/team 用了（分 season），并逐字打印调用行。
只读，不改任何东西。
"""
import glob, io, json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')

ROOT = r'D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL'
PRIMS = ['WholeReduceSum', 'BlockReduceSum', 'ReduceSum', 'CumSum', 'ArithProgression',
         'Select', 'WholeReduceMax', 'ReduceMax', 'BlockReduceMax', 'Duplicate']

files = sorted(glob.glob(os.path.join(ROOT, '*.jsonl')))
print('jsonl files: %d' % len(files))

# 第一遍：只保留含原语的记录（流式，省内存）
keep = []
tot = 0
for p in files:
    fn = os.path.basename(p)
    if fn in ('index.jsonl', 'docs_analysis.jsonl'):
        continue
    with io.open(p, encoding='utf-8', errors='replace') as f:
        for ln, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            tot += 1
            c = r.get('content') or ''
            if not isinstance(c, str):
                continue
            hit = [x for x in PRIMS if x in c]
            if hit:
                keep.append(dict(file=fn, ln=ln, op=r.get('operator', ''), team=r.get('team', ''),
                                 season=r.get('season', ''), path=r.get('path', ''),
                                 f=r.get('file', ''), prims=hit, content=c))
print('scanned records: %d ; keep: %d' % (tot, len(keep)))

print('\n=== 原语 -> 记录数 / 涉及 operator 数 ===')
for prim in PRIMS:
    hit = [r for r in keep if prim in r['prims']]
    ops = sorted(set(r['op'] for r in hit))
    seasons = sorted(set(r['season'] for r in hit))
    print('%-18s %4d 条  ops=%d  seasons=%s' % (prim, len(hit), len(ops), ','.join(seasons)))

print('\n=== radius 相关记录（上一届同题） ===')
rad = [r for r in keep if re.search(r'radius', (r['op'] + r['path'] + r['f']), re.I)]
print('records: %d' % len(rad))
for r in rad:
    print('  %-50s team=%-12s prims=%s' % (r['op'][:50], r['team'][:12], ','.join(sorted(set(r['prims'])))))

print('\n=== 逐字调用行（每个原语最多 6 条去重，优先 radius/elec） ===')
def prio(r):
    return (0 if re.search(r'radius', r['op'] + r['path'], re.I) else 1,
            0 if r['season'] == '电赛' else 1, r['op'])
for prim in PRIMS:
    print('\n--- %s ---' % prim)
    seen, n = set(), 0
    for r in sorted([x for x in keep if prim in x['prims']], key=prio):
        for code_line in r['content'].split('\n'):
            if prim in code_line:
                s = code_line.strip()
                key = re.sub(r'\s+', '', s)
                if key in seen or len(s) < 6:
                    continue
                seen.add(key)
                print('  [%s|%s|%s] %s' % (r['season'][:6], r['team'][:12], r['op'][:20], s[:140]))
                n += 1
                break
        if n >= 6:
            break
