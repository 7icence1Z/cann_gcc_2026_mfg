# -*- coding: utf-8 -*-
"""m1-micro / v343-tinypro 分支活性检验（S6 口径）

S4（hostsim --all）**不设 seg**：`tools/radius_hostsim.py` 只有在 `RADIUS_SEG=1` /
`--seg` 时才把 `a.seg` 按 `bx` 置位，否则把那行替换成空语句 ⇒ `a.seg=0` ⇒ 整族变体
退化（AGENTS §8.5 那条陷阱）。所以 S4 对我这段 `a.seg` 内的改动**零覆盖**，
刚才 mutate.py 读数一字不差就是这条陷阱本身，不是"分支没写对"。

S6（`tools/cell_diff.py`）设 `RADIUS_SEG=1 RADIUS_BXMODE=1` ⇒ `a.seg=(bx>1)`、
`a.bx=px.size()-1`、`a.by=py.size()-1`，PLAN 里 bx=by=5 那一类用例 **by=5 > 0**
⇒ 本包的预取分支在 S6 下是**活的**。本脚本用一次强变异（把 py 的每次读 +1）来证明它。

判据：变异后 cell_diff 的逐格不一致数必须变化；若不变，说明分支仍未被执行。
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'ops/radius/v343-tinypro/op_kernel/radius.cpp'
OUT = ROOT / 'build/research/tinypro/mut_macro.cpp'

text = SRC.read_text(encoding='utf-8')
old = '#define RADIUS_PYAT(t) (pyPre ? pyv[(t)] : a.py[(t)])'
new = '#define RADIUS_PYAT(t) (pyPre ? (pyv[(t)] + 1) : a.py[(t)])   /* MUTANT */'
assert text.count(old) == 1, 'macro anchor not unique'
text = text.replace(old, new)
assert '\r' not in text
OUT.write_text(text, encoding='utf-8', newline='\n')

env = dict(os.environ)
env['PYTHONUTF8'] = '1'
env['PYTHONIOENCODING'] = 'utf-8'

for name, kernel in (('baseline v343', SRC), ('mutant py+1', OUT)):
    r = subprocess.run([sys.executable, '-B', 'tools/cell_diff.py', '--kernel', str(kernel),
                        '--strict-on-implemented'],
                       cwd=str(ROOT), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    out = (r.stdout or '') + (r.stderr or '')
    rows = [ln.strip() for ln in out.splitlines() if 'wrap' in ln or '判定' in ln]
    print('=== %s (rc=%d)' % (name, r.returncode))
    for ln in rows[:6]:
        print('   ', ln)
