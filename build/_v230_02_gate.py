# -*- coding: utf-8 -*-
"""[v230] 锁内跑门禁：pre_submit.py（--base v218-wrapscan），原文落 build/_v230_gate.log（LF-only）。"""
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v230_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v230_gate.log')
CMD = [sys.executable, 'tools/pre_submit.py', 'ops/radius/v230-wrapexcl',
       '--base', 'ops/radius/v218-wrapscan']


def main():
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    with gate_lock() as waited:
        print('[lock] acquired (waited %.0fs)' % waited)
        p = subprocess.run(CMD, cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding='utf-8', errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    print('$ ' + ' '.join(CMD))
    print(out)
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('$ ' + ' '.join(CMD) + '\n')
        fh.write('rc=%d\n' % p.returncode)
        fh.write(out)
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('[log] build/_v230_gate.log  rc=%d' % p.returncode)
    return 0 if p.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
