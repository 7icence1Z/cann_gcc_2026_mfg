# -*- coding: utf-8 -*-
"""[v229] 门禁：python tools/pre_submit.py ops/radius/v229-pystart --base ops/radius/v218-wrapscan

    * 必须先拿共享门禁锁（pre_submit 自己会写 build/radius_io.exe + build/cell_diff/*）；
    * 显式给 PYTHONIOENCODING=utf-8（否则 S4 的 "处不一致" 正则匹配不上 ⇒ 假 FAIL）；
    * 输出逐字写 build/_v229_04_gate.log（LF-only），并单独把 S6 / RESULT 行打出来。

    用法：python build/_v229_04_gate.py
"""
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v229_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v229_04_gate.log')


def main():
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    with gate_lock():
        p = subprocess.run([sys.executable, 'tools/pre_submit.py',
                            'ops/radius/v229-pystart',
                            '--base', 'ops/radius/v218-wrapscan'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', env=env, cwd=ROOT)
    out = (p.stdout or '') + (p.stderr or '')
    print(out, end='')
    text = out if out.endswith('\n') else out + '\n'
    text += 'exit=%d\n' % p.returncode
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    data = open(LOG, 'rb').read()
    assert b'\r\n' not in data and b'\r' not in data
    ctrl = [c for c in data if c < 0x20 and c not in (0x0a, 0x09)]
    assert not ctrl, ctrl[:8]
    print('WROTE', LOG)
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
