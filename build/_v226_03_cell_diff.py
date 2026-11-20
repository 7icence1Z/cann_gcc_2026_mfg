# -*- coding: utf-8 -*-
"""[v226] cell_diff 归因（拿共享门禁锁，避免 build/radius_io.exe 与
    build/cell_diff/case%02d.txt 并发串味 —— AGENTS.md §8.3）。

    * 打印 cell_diff 实际使用的 tools/radius_ref.py md5 与格数（这是"跑的那一刻"的值）；
    * 打印目标格 wrap-pxbatch-global-scan 的 cell dict（确认参照语义没被改）；
    * --kernel 传 .cpp 完整路径 + --strict-on-implemented --verbose；
    * 输出同时写 build/_v226_03_cell_diff.log（LF-only）。

    用法：python build/_v226_03_cell_diff.py
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _v226_lock import gate_lock  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = os.path.join(ROOT, 'tools', 'radius_ref.py')
KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v226-pxbatch', 'op_kernel', 'radius.cpp')
LOG = os.path.join(ROOT, 'build', '_v226_03_cell_diff.log')
CELL = 'wrap-pxbatch-global-scan'


def md5(path):
    import hashlib
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest()


def main():
    spec = importlib.util.spec_from_file_location('radius_ref', REF)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = [c['name'] for c in mod.MATRIX]
    head = [
        '=' * 78,
        '[v226] cell_diff  —— 跑的那一刻：radius_ref.py md5 = %s  格数 = %d' % (md5(REF), len(names)),
        '核包 = ops/radius/v226-pxbatch/op_kernel/radius.cpp  md5 = %s' % md5(KERNEL),
        '目标格 %s 存在? %s' % (CELL, CELL in names),
        '目标格定义 = %r' % (mod._CELL_BY_NAME[CELL] if CELL in names else None),
        '=' * 78,
    ]
    for ln in head:
        print(ln)
    if CELL not in names:
        return 2
    with gate_lock():
        p = subprocess.run([sys.executable, 'tools/cell_diff.py', '--kernel', KERNEL,
                            '--strict-on-implemented', '--verbose'],
                           capture_output=True, text=True, encoding='utf-8',
                           errors='replace', cwd=ROOT)
    out = (p.stdout or '') + (p.stderr or '')
    print(out, end='')
    text = '\n'.join(head) + '\n' + out
    if not text.endswith('\n'):
        text += '\n'
    text += 'cell_diff rc = %d\n' % p.returncode
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    assert b'\r\n' not in open(LOG, 'rb').read()
    print('WROTE', LOG)
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
