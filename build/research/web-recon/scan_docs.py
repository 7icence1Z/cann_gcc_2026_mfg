# -*- coding: utf-8 -*-
"""扫 docs_analysis.jsonl / code_skill.jsonl / code_elec.jsonl / code_s5s6_2024.jsonl 找 radius / 近邻 / 分块复用 相关条目。"""
import json, io, os, re

BASE = r'refs/算子库_JSONL数据集/算子库_JSONL'
OUT = r'build/research/web-recon'
PAT = re.compile(r'radius|球查询|ball_query|近邻|点云|网格|cell|hash|分块|tile', re.I)

files = ['docs_analysis.jsonl', 'code_skill.jsonl']
lines_out = []
for fn in files:
    p = os.path.join(BASE, fn)
    if not os.path.exists(p):
        continue
    n = 0
    hits = 0
    with io.open(p, encoding='utf-8') as f:
        for ln, line in enumerate(f, 1):
            n += 1
            if not line.strip():
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            blob = json.dumps(d, ensure_ascii=False)
            if not re.search(r'radius|球查询|ball_query|点云', blob, re.I):
                continue
            hits += 1
            keys = list(d.keys())
            title = d.get('title') or d.get('name') or d.get('file') or d.get('path') or ''
            body = d.get('content') or d.get('text') or d.get('summary') or ''
            lines_out.append('=== %s L%d  keys=%s' % (fn, ln, keys))
            lines_out.append('  title: %s' % str(title)[:200])
            if isinstance(body, str):
                # 打命中点周围 200 字
                m = re.search(r'radius|球查询|ball_query|点云', body, re.I)
                if m:
                    s = max(0, m.start() - 150)
                    lines_out.append('  ctx: %s' % body[s:m.start() + 250].replace('\n', ' '))
            lines_out.append('')
    lines_out.append('### %s 总行 %d，命中 %d' % (fn, n, hits))
    lines_out.append('')

with io.open(os.path.join(OUT, 'docs_skill_hits.txt'), 'w', encoding='utf-8', newline='\n') as g:
    g.write('\n'.join(lines_out) + '\n')
print('\n'.join(lines_out[-6:]))
