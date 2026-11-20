# -*- coding: utf-8 -*-
"""m1-micro / v343-tinypro 分支活性检验（mutation test）

目的：证明本地 hostsim 的 519 条用例里，**新加的 py 预取分支真的被执行过**。
做法：把 `pyv[t] = a.py[t];` 换成 `pyv[t] = a.py[t] + 1;`（只污染预取数组，不动 GM），
      再跑 `tools/radius_hostsim.py --all`。
      若分支是死代码 ⇒ 读数与基线一字不差（64/519）；
      若分支活着 ⇒ 至少那 17 条 `by > 1` 的用例输出被改 ⇒ 不一致数上升。
清场：只写在 build/research/tinypro/ 里，不碰 ops/。
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'ops/radius/v343-tinypro/op_kernel/radius.cpp'
OUT = ROOT / 'build/research/tinypro/mut_py.cpp'

text = SRC.read_text(encoding='utf-8')
old = """        for (; t < a.by; ++t) {
            pyv[t] = a.py[t];
        }"""
new = """        for (; t < a.by; ++t) {
            pyv[t] = a.py[t] + 1;   /* MUTANT */
        }"""
assert text.count(old) == 1, 'tail-loop anchor not unique: %d' % text.count(old)
text = text.replace(old, new)
assert '\r' not in text
OUT.write_text(text, encoding='utf-8', newline='\n')

for name, kernel in (('baseline v343', SRC), ('mutant py+1', OUT)):
    r = subprocess.run([sys.executable, '-B', 'tools/radius_hostsim.py', '--all',
                        '--kernel', str(kernel)],
                       cwd=str(ROOT), capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    tail = [ln for ln in (r.stdout or '').splitlines() if '用例' in ln and '不一致' in ln]
    print('%-14s rc=%d  %s' % (name, r.returncode, tail[-1] if tail else '(no summary)'))
