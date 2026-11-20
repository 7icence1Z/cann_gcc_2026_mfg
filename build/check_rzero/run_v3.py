# -*- coding: utf-8 -*-
"""跑 V3（tools/pre_submit.py）并把结果按 UTF-8 存到 build/check_rzero/V3_pre_submit.txt。"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

CMD = [sys.executable, os.path.join(ROOT, 'tools', 'pre_submit.py'),
       'ops/radius/v216-rzero', '--base', 'ops/radius/v115-suffixlocal']

p = subprocess.run(CMD, cwd=ROOT, capture_output=True, text=True,
                   encoding='utf-8', errors='replace')
out = (p.stdout or '') + (p.stderr or '')
head = '$ python tools/pre_submit.py ops/radius/v216-rzero --base ops/radius/v115-suffixlocal\n'
head += '# 退出码 %d\n\n' % p.returncode
with open(os.path.join(HERE, 'V3_pre_submit.txt'), 'w', encoding='utf-8', newline='\n') as f:
    f.write(head + out)
print(head + out)
sys.exit(0 if p.returncode == 0 else 1)
