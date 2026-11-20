# -*- coding: utf-8 -*-
"""[v227] 在 build/.gate.lock 下跑两道共享工具门禁，并把**原始输出**逐字存档。

为什么必须加锁：tools/pre_submit.py 与 tools/cell_diff.py 都写死共享路径
（build/radius_io.exe、build/cell_diff/case%02d.txt），且这些缓存路径**不含内容签名**。
并发跑会互相读到对方的 exe/用例 ⇒ 假 PASS / 假 0 差。锁内重跑的那一次才算数。
"""
import hashlib
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v227_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v227_gate.log')
PKG = os.path.join('ops', 'radius', 'v227-pxbatchk')
BASE = os.path.join('ops', 'radius', 'v218-wrapscan')
KERNEL = os.path.join(ROOT, PKG, 'op_kernel', 'radius.cpp')
CRLF = 0


def md5(p):
    with open(p, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


def run(cmd):
    e = dict(os.environ)
    e['PYTHONIOENCODING'] = 'utf-8'
    p = subprocess.run(cmd, cwd=ROOT, capture_output=True, env=e)
    out = p.stdout.decode('utf-8', 'replace')
    err = p.stderr.decode('utf-8', 'replace')
    return p.returncode, norm(out), norm(err)


def norm(s):
    """子进程输出里的 CRLF 统一成 LF（本仓纪律：生成物一律 LF），并记下行数。"""
    global CRLF
    CRLF += s.count('\r\n')
    s2 = s.replace('\r\n', '\n')
    CRLF += s2.count('\r')
    return s2.replace('\r', '\n')


def main():
    buf = []
    buf.append('=' * 78)
    buf.append('[v227] 门禁（全部在 build/.gate.lock 临界区内执行）')
    buf.append('kernel = %s' % KERNEL)
    buf.append('kernel md5 = %s  bytes = %d  lines = %d'
               % (md5(KERNEL), os.path.getsize(KERNEL),
                  len(io.open(KERNEL, encoding='utf-8').read().split('\n')) - 1))
    rc1 = rc2 = -1
    with gate_lock():
        buf.append('')
        buf.append('$ python tools/pre_submit.py %s --base %s' % (PKG, BASE))
        rc1, out, err = run([sys.executable, 'tools/pre_submit.py', PKG, '--base', BASE])
        buf.append('--- stdout ---')
        buf.append(out.rstrip())
        if err.strip():
            buf.append('--- stderr ---')
            buf.append(err.rstrip())
        buf.append('[exit code: %d]' % rc1)

        buf.append('')
        buf.append('$ python tools/cell_diff.py --kernel %s --strict-on-implemented --verbose'
                   % KERNEL)
        rc2, out2, err2 = run([sys.executable, 'tools/cell_diff.py', '--kernel', KERNEL,
                               '--strict-on-implemented', '--verbose'])
        buf.append('--- stdout ---')
        buf.append(out2.rstrip())
        if err2.strip():
            buf.append('--- stderr ---')
            buf.append(err2.rstrip())
        buf.append('[exit code: %d]' % rc2)
    buf.append('')
    buf.append('[v227] 门禁结论: pre_submit rc=%d, cell_diff rc=%d' % (rc1, rc2))
    buf.append('[v227] 存档说明: 两个子进程的原始输出里共 %d 处 CRLF/CR 已被归一为 LF'
               '（内容一字未改，只为守住"生成物一律 LF"）' % CRLF)
    text = '\n'.join(buf) + '\n'
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    assert b'\r\n' not in text.encode('utf-8')
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, '日志有控制字符 %r' % bad[:8]
    print(text)
    print('WROTE', LOG)


if __name__ == '__main__':
    main()
