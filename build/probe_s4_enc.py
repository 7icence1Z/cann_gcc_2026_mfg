# -*- coding: utf-8 -*-
"""验证一个怀疑：pre_submit.py 的 run() 用 encoding='utf-8' 解码子进程 stdout，
而 hostsim 在未设 PYTHONIOENCODING 时会按 locale(cp936) 写中文 ⇒ S4 汇总行的
`用例` 二字被替换掉 ⇒ 汇总正则不匹配 ⇒ 假 FAIL（"没有输出汇总"）。

本脚本按 pre_submit.py 的完全相同方式（cwd=ROOT, encoding='utf-8',
errors='replace'）跑 hostsim 两次：一次不注入 PYTHONIOENCODING，一次注入 utf-8，
并对两次的 stdout 跑同一条正则。
"""
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
KER = 'ops/radius/v219-wraplocal/op_kernel/radius.cpp'
REGEX = r'(\d+)\s*用例,\s*(\d+)\s*处不一致'


def run_once(env_extra):
    env = dict(os.environ)
    env.pop('PYTHONIOENCODING', None)
    env.update(env_extra)
    r = subprocess.run([PY, 'tools/radius_hostsim.py', '--all', '--kernel', KER],
                       cwd=str(ROOT), capture_output=True, text=True,
                       encoding='utf-8', errors='replace', env=env)
    out = (r.stdout or '') + (r.stderr or '')
    m = re.search(REGEX, out)
    return r.returncode, m, out


for label, extra in (('no PYTHONIOENCODING', {}),
                     ('PYTHONIOENCODING=utf-8', {'PYTHONIOENCODING': 'utf-8'})):
    rc, m, out = run_once(extra)
    print('---', label, '---')
    print('rc      =', rc)
    print('regex   =', m.groups() if m else 'NO MATCH  <-- S4 会假 FAIL')
    print('last200 =', repr(out.strip().splitlines()[-1][:160]) if out.strip() else '(empty)')
