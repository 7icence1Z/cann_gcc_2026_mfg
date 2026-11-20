# -*- coding: utf-8 -*-
"""在 refs 的 CANN 算子库 JSONL 里找**真实代码**用 `GatherMask` / `CompareScalar` 的写法。

目的：本仓这两个 API 的调用形态**从未在真机上成功执行过**（v344 的 seg 钩子根本没被触发），
而自建 shim 只是我们自己的猜测。这里去捞别人（真实算子）的调用点，看
  ① mask 缓冲怎么开、多大；② `GatherMask` 第 6 参到底传什么；③ count 传精确值还是对齐值。
"""
import io, json, os, re, sys
sys.stdout.reconfigure(encoding='utf-8')

BASE = r'D:\cann_gcc_2026_mfg\refs\算子库_JSONL数据集\算子库_JSONL'
FILES = ['code_cann.jsonl', 'code_skill.jsonl', 'code_s5s6_2024.jsonl', 'code_elec.jsonl']

pat_gm = re.compile(r'GatherMask\s*\(')
pat_cs = re.compile(r'CompareScalar\s*\(')

hits = []
for fn in FILES:
    p = os.path.join(BASE, fn)
    if not os.path.exists(p):
        print('skip(missing) %s' % fn)
        continue
    nline = 0
    with io.open(p, encoding='utf-8', errors='replace') as f:
        for line in f:
            nline += 1
            if 'GatherMask' not in line and 'CompareScalar' not in line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                continue
            # 收集本行所有字符串字段
            txts = []
            def walk(v):
                if isinstance(v, str):
                    txts.append(v)
                elif isinstance(v, dict):
                    for x in v.values():
                        walk(x)
                elif isinstance(v, list):
                    for x in v:
                        walk(x)
            walk(o)
            for t in txts:
                if len(t) < 40:
                    continue
                ng = len(pat_gm.findall(t))
                nc = len(pat_cs.findall(t))
                if ng or nc:
                    key = ''
                    for k in ('name', 'path', 'id', 'title', 'repo'):
                        if isinstance(o.get(k), str):
                            key = o[k]
                            break
                    hits.append((fn, nline, key, ng, nc, t))
    print('%s: lines=%d' % (fn, nline))

print('\nTOTAL hits = %d' % len(hits))
both = [h for h in hits if h[3] and h[4]]
print('同时含两个 API 的 = %d' % len(both))

def show(h, tag):
    fn, nline, key, ng, nc, t = h
    print('\n================ %s  %s:%d  key=%s  GM=%d CS=%d  (%d B)'
          % (tag, fn, nline, key[:80], ng, nc, len(t.encode())))
    lines = t.split('\n')
    idxs = [i for i, l in enumerate(lines) if 'GatherMask' in l or 'CompareScalar' in l]
    shown = set()
    for i in idxs[:4]:
        for j in range(max(0, i - 22), min(len(lines), i + 6)):
            if j in shown:
                continue
            shown.add(j)
            print('%5d| %s' % (j + 1, lines[j][:200]))
        print('   ---')
    if not idxs:
        print(t[:1500])

for h in both[:2]:
    show(h, 'BOTH')
for h in [x for x in hits if x[3]][:2]:
    show(h, 'GATHMASK')
