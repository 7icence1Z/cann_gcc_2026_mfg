# -*- coding: utf-8 -*-
"""[v226] 再跑一次 cell_diff，用**当前** tools/radius_ref.py（格数会被 lead 继续加）：
    持 build/.gate.lock（cell_diff 经 hostsim 写固定路径 build/radius_io.exe）。

    * 跑前跑后各记一次 md5（含 cell_diff.py / radius_ref.py / radius_hostsim.py / kernel），
      漂移就显式打出来 —— 纪律 8.3；
    * 额外打出 ref 的格数与目标格定义，证明"跑的那一刻参照是哪一版、目标格语义没变"；
    * 输出 build/_v226_03_cell_diff_now.log（LF-only）。

    用法：python build/_v226_celldiff_now.py
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v226_03_cell_diff_now.log')
KERNEL = 'ops/radius/v226-pxbatch/op_kernel/radius.cpp'
WATCH = ['tools/cell_diff.py', 'tools/radius_ref.py', 'tools/radius_hostsim.py', KERNEL]
CELL = 'wrap-pxbatch-global-scan'


def md5(p):
    with open(os.path.join(ROOT, p), 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def ref_info():
    spec = importlib.util.spec_from_file_location('radius_ref_watch',
                                                  os.path.join(ROOT, 'tools/radius_ref.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    names = [c['name'] for c in mod.MATRIX]
    d = mod._CELL_BY_NAME.get(CELL)
    return len(names), (CELL in names), d


def acquire(timeout=1800):
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ('v226celldiff pid=%d %s\n'
                          % (os.getpid(), time.strftime('%Y-%m-%d %H:%M:%S'))).encode('ascii'))
            os.close(fd)
            return time.time() - t0
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise SystemExit('抢锁超时 %ds（%s 一直被占）' % (timeout, LOCK))
            time.sleep(3)


def main():
    waited = acquire()
    before = {p: md5(p) for p in WATCH}
    ncells, has_cell, celldef = ref_info()
    lines = []
    try:
        lines.append('== v226-pxbatch cell_diff（当前 ref；持 build/.gate.lock，等锁 %.1fs）==' % waited)
        lines.append('时间 = %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
        lines.append('命令 = python tools/cell_diff.py --kernel %s --strict-on-implemented --verbose' % KERNEL)
        lines.append('跑之前 md5：')
        for p in WATCH:
            lines.append('  %-46s %s' % (p, before[p]))
        lines.append('ref 格数 = %d   目标格 %s 存在 = %s' % (ncells, CELL, has_cell))
        lines.append('目标格定义 = %r' % (celldef,))
        lines.append('')
        p = subprocess.run([sys.executable, 'tools/cell_diff.py', '--kernel', KERNEL,
                            '--strict-on-implemented', '--verbose'],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        lines.append('---- stdout/stderr 逐字 ----')
        lines.append(out.rstrip('\n'))
        lines.append('---- 逐字结束 ----')
        after = {q: md5(q) for q in WATCH}
        drift = [q for q in WATCH if before[q] != after[q]]
        lines.append('跑之后 md5 漂移的文件 = %s' % (drift if drift else '无'))
        lines.append('cell_diff rc = %d' % p.returncode)
    finally:
        try:
            os.remove(LOCK)
        except FileNotFoundError:
            pass
        text = '\n'.join(lines) + '\n'
        with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        print(text[-2600:])
        print('WROTE', LOG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
