# -*- coding: utf-8 -*-
"""m1-micro / v343-tinypro 与基线 v332 的**逐字节等价**检验（S6 口径，含 seg 分支）

做法：用 `tools/cell_diff.py` 自己的 12 个 IO 用例（其中 bx=by=5 / bx=4 / bx=2 这类
用例 `by > 0`，正是本包改动的分支）分别跑基线与本包，**逐字节**比对 12 个输出文件。
cell_diff 每次跑完把结果写在 WORK/out%02d.txt，所以跑完立刻抓一份快照再跑下一个。
"""
import glob
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT / 'build/cell_diff'   # tools/cell_diff.py 自己的 WORK
SNAP = ROOT / 'build/research/tinypro/snap'
BASE = ROOT / 'ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp'
MINE = ROOT / 'ops/radius/v343-tinypro/op_kernel/radius.cpp'

env = dict(os.environ)
env['PYTHONUTF8'] = '1'
env['PYTHONIOENCODING'] = 'utf-8'
WORK.mkdir(parents=True, exist_ok=True)

snaps = {}
for tag, kernel in (('v332', BASE), ('v343', MINE)):
    for f in glob.glob(str(WORK / 'out*.txt')):
        os.remove(f)
    r = subprocess.run([sys.executable, '-B', 'tools/cell_diff.py', '--kernel', str(kernel)],
                       cwd=str(ROOT), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    if r.returncode != 0:
        print('%s cell_diff rc=%d\n%s' % (tag, r.returncode, (r.stdout or '')[-1200:]))
        sys.exit(1)
    dst = SNAP / tag
    if dst.is_dir():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for f in sorted(glob.glob(str(WORK / 'out*.txt'))):
        shutil.copy2(f, dst / Path(f).name)
    snaps[tag] = dst

names = sorted(p.name for p in (SNAP / 'v332').iterdir())
print('用例文件数 =', len(names))
bad = 0
for n in names:
    a = (SNAP / 'v332' / n).read_bytes()
    b = (SNAP / 'v343' / n).read_bytes()
    same = (a == b)
    if not same:
        bad += 1
    print('  %-14s %6d B  %s' % (n, len(a), 'IDENTICAL' if same else 'DIFF'))
print('\n结果: %d/%d 逐字节相同 ⇒ %s' % (len(names) - bad, len(names),
                                       'v343 与 v332 输出等价' if bad == 0 else '不等价'))
