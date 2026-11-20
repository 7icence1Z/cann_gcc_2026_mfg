# -*- coding: utf-8 -*-
"""[v235] 门禁：拿 build/.gate.lock 串行跑
      python tools/pre_submit.py v235-bxfallback --base ops/radius/v218-wrapscan
   日志 -> build/_v235_gate.log（LF-only）。

锁的约定照 build/.gate.lock 既有实现：
    os.open(LOCK, O_CREAT | O_EXCL | O_WRONLY) 成功即持有；占用时 sleep(3) 重试；
    try/finally 里 os.unlink。
（S4 的 hostsim --all 与 S6 的 cell_diff 都会写 build/ 下的固定路径，必须串行。）
"""
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v235_gate.log')
CMD = [sys.executable, 'tools/pre_submit.py', 'ops/radius/v235-bxfallback',
       '--base', 'ops/radius/v218-wrapscan']


def acquire(timeout=3600):
    t0 = time.time()
    waited = 0.0
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, (str(os.getpid()) + ' v235bxfallback ' +
                          time.strftime('%H:%M:%S')).encode())
            os.close(fd)
            return waited
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise RuntimeError('gate lock timeout: %s' % LOCK)
            waited += 3.0
            time.sleep(3)


def main():
    waited = acquire()
    try:
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        p = subprocess.run(CMD, cwd=ROOT, env=env, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        rc = p.returncode
    finally:
        try:
            os.unlink(LOCK)
        except FileNotFoundError:
            pass

    head = ['$ ' + ' '.join(CMD), 'rc=%d' % rc,
            '[lock] acquired build/.gate.lock (waited %.0fs)' % waited, '']
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(head) + out + ('\n' if not out.endswith('\n') else ''))
    assert b'\r' not in open(LOG, 'rb').read(), 'CR in gate log'
    print('\n'.join(head) + out)
    print('[log] build/_v235_gate.log  (LF-only)')
    return rc


if __name__ == '__main__':
    sys.exit(main())
