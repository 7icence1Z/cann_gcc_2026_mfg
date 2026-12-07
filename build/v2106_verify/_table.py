# -*- coding: utf-8 -*-
""" [v2106] 生成 NOTES.md 里 C5-A 的逐例装载次数表（数据全部来自 build/v2106_gate/_gate.log 的探针）"""
import io, re

L = io.open('build/v2106_gate/_gate.log', encoding='utf-16').read().split('\n')
CASES = {}
cur = None
for ln in L:
    m = re.match(r'  (\S+)\s+n=(\d+)\s+m=(\d+)\s+d=(\d) k=(\d+)\s+r=(\S+)\s+f16=(\d) ign=(\d) same=(\d) hot=(\d)\s+A==B: (\w+)', ln)
    if m:
        cur = {'name': m.group(1), 'n': int(m.group(2)), 'm': int(m.group(3)), 'd': int(m.group(4)),
               'k': int(m.group(5)), 'r': m.group(6), 'f16': int(m.group(7))}
        CASES[m.group(1)] = cur
        continue
    if cur is None:
        continue
    mm = re.search(r'rm_runs=(\d+) rm_cells=(\d+) \(merge ([\d.]+)x\)\s+fk_q=(\d+) fk_done=(\d+) fk_tail=(\d+)', ln)
    if mm and 'rm' not in cur:
        cur['rm'] = tuple(int(mm.group(i)) for i in (1, 2, 4, 5, 6))

PICK = ['c4-real', 'c4-r012', 'c4-k32', 'c4-ign', 'c4-f16', 'c4-k512',
        'c5-f32', 'c5-f16', 'd3-k128', 'c6-k31', 'c6-k25', 'nofit-m2k',
        'c3-ign', 'c3-k32-m800', 'c3-r050-k32', 'c6-k5-m9k', 'c6-k7-n4k', 'c6-k15-r050']
out = ['| case | D | dtype | k | r | n | m | pool-load calls (40 cores) | after merge | ratio | fewer calls/core | queries/core | fk q/done/tail |',
       '|---|---|---|---|---|---|---|---|---|---|---|---|---|']
for nm in PICK:
    c = CASES.get(nm)
    if c is None or 'rm' not in c:
        out.append('| %s | - | - | - | - | - | - | 未进 40 核 CSR（探针 0） | - | - | - | - | - |' % nm)
        continue
    runs, cells, fq, fd, ft = c['rm']
    out.append('| %s | %d | %s | %d | %s | %d | %d | %d | %d | %.2fx | %.1f | %.1f | %d / %d / %d |'
               % (nm, c['d'], 'f16' if c['f16'] else 'f32', c['k'], c['r'], c['n'], c['m'], cells, runs,
                  cells / runs if runs else 0.0, (cells - runs) / 40.0, c['m'] / 40.0, fq, fd, ft))
print('\n'.join(out))
