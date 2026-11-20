# -*- coding: utf-8 -*-
"""在 refs 的 CANN 算子库里专挑 **radius 同题**的代码，看别人怎么写 `GatherMask` / `CompareScalar`。

另外把**所有** `CompareScalar(` 的真实调用行 + 掩码缓冲开法打出来（本仓这两个 API 从未真机跑通）。
"""
import io, json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')

BASE = r'D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL'
FILES = ['code_cann.jsonl', 'code_skill.jsonl', 'code_s5s6_2024.jsonl', 'code_elec.jsonl']

radius = []
cs_ctx = []

def walkstr(o, out):
    if isinstance(o, str):
        out.append(o)
    elif isinstance(o, dict):
        for x in o.values():
            walkstr(x, out)
    elif isinstance(o, list):
        for x in o:
            walkstr(x, out)

for fn in FILES:
    p = os.path.join(BASE, fn)
    with io.open(p, encoding='utf-8', errors='replace') as f:
        for nline, line in enumerate(f, 1):
            low = line.lower()
            if 'radius' in low and ('gathermask' in low or 'comparescalar' in low):
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                txts = []
                walkstr(o, txts)
                key = ''
                for k in ('name', 'path', 'id', 'title', 'repo'):
                    if isinstance(o.get(k), str):
                        key = o[k]
                        break
                for t in txts:
                    if len(t) > 200 and 'Radius' in t or (len(t) > 200 and 'radius' in t):
                        radius.append((fn, nline, key, t))
            if 'CompareScalar(' in line:
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                txts = []
                walkstr(o, txts)
                key = ''
                for k in ('name', 'path', 'id', 'title', 'repo'):
                    if isinstance(o.get(k), str):
                        key = o[k]
                        break
                for t in txts:
                    if 'CompareScalar(' in t:
                        cs_ctx.append((fn, nline, key, t))

print('radius 相关候选文档 = %d ; 含 CompareScalar 的文档 = %d' % (len(radius), len(cs_ctx)))

print('\n######## 一、radius 同题里出现 GatherMask/CompareScalar 的 ########')
for fn, nline, key, t in radius[:6]:
    print('\n=========== %s:%d  %s' % (fn, nline, key[:100]))
    lines = t.split('\n')
    idxs = [i for i, l in enumerate(lines) if 'GatherMask(' in l or 'CompareScalar(' in l]
    print('   （%d 行，命中 %d 处）' % (len(lines), len(idxs)))
    shown = set()
    for i in idxs[:3]:
        for j in range(max(0, i - 18), min(len(lines), i + 4)):
            if j in shown:
                continue
            shown.add(j)
            print('%5d| %s' % (j + 1, lines[j][:190]))
        print('   ---')

print('\n######## 二、所有 CompareScalar 调用行（去重） ########')
seen = set()
for fn, nline, key, t in cs_ctx:
    for l in t.split('\n'):
        s = l.strip()
        if 'CompareScalar(' in s and s not in seen:
            seen.add(s)
            print('%-46s | %s' % (key.strip()[-44:], s[:170]))
print('\n去重后 %d 种写法' % len(seen))
