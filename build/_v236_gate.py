# -*- coding: utf-8 -*-
"""[v236] 串行加锁跑门禁：先抢 build/.gate.lock，再跑 pre_submit.py，日志写 build/_v236_gate.log（LF-only）。

锁的既有约定（与其它包一致）：os.open(LOCK, O_CREAT|O_EXCL|O_WRONLY)；占用则 sleep(3) 重试；
try/finally 里 unlink。门禁会用到共享的 build/radius_sim.cpp / build/radius_io.exe 固定临时名，
所以必须串行 —— 这是纪律 8.3。
"""
import os
import subprocess
import sys
import time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
sys.stderr.reconfigure(encoding='utf-8', errors='replace')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v236_gate.log')
CMD = [sys.executable, 'tools/pre_submit.py', 'ops/radius/v236-dgeneric',
       '--base', 'ops/radius/v218-wrapscan']


def acquire():
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ('%d\n' % os.getpid()).encode('ascii'))
            os.close(fd)
            return time.time() - t0
        except FileExistsError:
            time.sleep(3)


def main():
    waited = acquire()
    try:
        t0 = time.time()
        # 必须显式 UTF-8：本机 sys.stdout.encoding == gbk（管道），而 pre_submit.py 用
        # encoding='utf-8' 解子进程输出 => 不设这个变量，hostsim 的 "519 用例, 64 处不一致"
        # 会被解成乱码、正则匹配不上、S4 报"没有输出汇总（编译失败？）"（假故障）。
        env = dict(os.environ)
        env['PYTHONIOENCODING'] = 'utf-8'
        p = subprocess.run(CMD, cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=env)
        out = p.stdout or ''
        err = p.stderr or ''
        elapsed = time.time() - t0
    finally:
        if os.path.exists(LOCK):
            os.unlink(LOCK)

    lines = []
    lines.append('$ %s %s' % (sys.executable, ' '.join(CMD[1:])))
    if waited >= 1.0:
        lines.append('# 等锁 %.0f s' % waited)
    lines.append(out.rstrip('\n'))
    if err.strip():
        lines.append('--- stderr ---')
        lines.append(err.rstrip('\n'))
    lines.append('rc=%d elapsed=%.1fs' % (p.returncode, elapsed))
    text = '\n'.join(lines) + '\n'
    with open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    assert b'\r' not in open(LOG, 'rb').read(), 'CRLF!'
    print(text)
    return 0 if p.returncode == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
