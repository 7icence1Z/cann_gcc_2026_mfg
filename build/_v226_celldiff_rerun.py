# -*- coding: utf-8 -*-
"""在 build/.gate.lock 保护下重跑 tools/cell_diff.py，拿当前 radius_ref.py 下的完整 12 条表。

理由：lead 的 `build/_v226_03_cell_diff.log` 是对**正确 kernel**（md5 ee7d1329…）跑的，
但它记录的 `radius_ref.py md5 = 3d64739d…  格数 = 62`；当前 ref 已是 `06145a66…  格数 = 64`。
本脚本给出一份"当前 ref + 当前 kernel"的完整读数，供 NOTES §4 引用。
（`tools/cell_diff.py` 经 hostsim 写固定路径 build/radius_io.exe ⇒ 必须先抢锁。）
"""
import hashlib
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v226_03_cell_diff_rerun.log')
KERNEL = 'ops/radius/v226-pxbatch/op_kernel/radius.cpp'
WATCH = ['tools/cell_diff.py', 'tools/radius_ref.py', 'tools/radius_hostsim.py', KERNEL]


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def acquire(timeout=1800):
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ('v226doc cell_diff pid=%d %s\n'
                          % (os.getpid(), time.strftime('%Y-%m-%d %H:%M:%S'))).encode('ascii'))
            os.close(fd)
            return time.time() - t0
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise SystemExit('抢锁超时 %ds（%s 一直被占）' % (timeout, LOCK))
            time.sleep(3)


def main():
    waited = acquire()
    before = {p: md5(os.path.join(ROOT, p)) for p in WATCH}
    lines = []
    try:
        lines.append('== v226-pxbatch cell_diff 重跑（持 build/.gate.lock，等锁 %.1fs）==' % waited)
        lines.append('时间 = %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
        lines.append('命令 = python tools/cell_diff.py --kernel %s --verbose' % KERNEL)
        lines.append('跑之前 md5：')
        for p in WATCH:
            lines.append('  %-46s %s' % (p, before[p]))
        lines.append('')
        p = subprocess.run([sys.executable, 'tools/cell_diff.py', '--kernel', KERNEL, '--verbose'],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        lines.append('---- stdout/stderr 逐字 ----')
        lines.append(out.rstrip('\n'))
        lines.append('---- 逐字结束 ----')
        after = {q: md5(os.path.join(ROOT, q)) for q in WATCH}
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
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
