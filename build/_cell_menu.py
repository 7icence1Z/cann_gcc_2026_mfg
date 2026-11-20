# -*- coding: utf-8 -*-
"""哪些语义格被真机打过、读了多少；哪些格从未打过。
口径：包 NOTES.md 里声明的语义格（`语义格：**cell**` 或 `S6 = cell`）+ build/shotlog.tsv 的实测读数。
"""
import io
import re
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
sys.path.insert(0, str(ROOT / 'tools'))
import radius_ref as R  # noqa: E402

# 1) shotlog: variant -> (time, c2prec, verdict)
shots = {}
txt = io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='').read().replace('\r\n', '\n')
for ln in txt.split('\n')[1:]:
    p = ln.split('\t')
    if len(p) < 6 or not p[0].strip():
        continue
    t, var, sid, c1, c2, note = p[0], p[1], p[2], p[3], p[4], p[5]
    m = re.search(r'0?\.\d+', c2)
    prec = m.group(0) if m else None
    shots[var.strip()] = dict(time=t.strip(), prec=prec, note=note.strip())

# 2) 包 -> 声明的语义格
pat = re.compile(r'(?:语义格[：:]\s*\*{0,2}|S6\s*=\s*`?)((?:full|suffix|closed|wrap|beyond)-[A-Za-z0-9\-]+)')
cell2pkg = {}
pkgs = sorted(ROOT.glob('ops/radius/v*/NOTES.md'))
for f in pkgs:
    t = io.open(f, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    var = f.parent.name
    for m in pat.finditer(t):
        c = m.group(1).rstrip('-')
        cell2pkg.setdefault(c, []).append(var)

rows = []
for name in R.MATRIX_NAMES:
    pk = cell2pkg.get(name, [])
    fired = [(v, shots[v]['prec']) for v in pk if v in shots]
    rows.append((name, pk, fired))

print('== 已真机打过（有 shotlog 行）的格 ==')
for name, pk, fired in rows:
    if fired:
        best = max([float(x[1]) for x in fired if x[1]] or [0])
        print('  %-38s %s' % (name, ', '.join('%s=%s' % (v, p) for v, p in fired)))
print()
print('== 有包、但该包没在 shotlog 里（= 未发射或未登记） ==')
for name, pk, fired in rows:
    un = [v for v in pk if v not in shots]
    if un:
        print('  %-38s %s' % (name, ', '.join(un)))
print()
print('== 从未被任何 NOTES 声明过的格（= 语义矩阵里的空白） ==')
for name, pk, fired in rows:
    if not pk:
        print('  ', name)
