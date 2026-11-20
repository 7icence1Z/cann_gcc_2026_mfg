# -*- coding: utf-8 -*-
"""在共享 build/.gate.lock 保护下重跑 tools/pre_submit.py（不覆盖 lead 的旧日志）。

为什么重跑：`build/_v226_04_gate.log` 的 `[S2] 8 文件齐备，合计 25049 B` 与当前 8 个
上传文件字节和 **25146 B** 差 **97 B**；而 UPLOAD_8 的其它 7 个文件与 v218 逐字节相同
（`tools/pre_submit.py` L40-45 + L91 就是 `sum(st_size)`），所以那次门禁的 kernel 是
**15914 B**，不是现在要上传的 **16011 B**（md5 ee7d1329…）。⇒ 旧 PASS 不对当前文件生效。

纪律：`tools/pre_submit.py` 的 S6 会驱动 `tools/cell_diff.py`，两者都经
`tools/radius_hostsim.py` 写**固定路径** `build/radius_io.exe`，与并发 agent 会串味
⇒ 必须先 `O_CREAT|O_EXCL` 抢 `build/.gate.lock`，跑完释放。
"""
import hashlib
import io
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOCK = os.path.join(ROOT, 'build', '.gate.lock')
LOG = os.path.join(ROOT, 'build', '_v226_04_gate_rerun.log')
VAR = 'ops/radius/v226-pxbatch'
BASE = 'ops/radius/v218-wrapscan'
WATCH = ['tools/pre_submit.py', 'tools/cell_diff.py', 'tools/radius_ref.py',
         'tools/radius_hostsim.py', 'ops/radius/v226-pxbatch/op_kernel/radius.cpp']


def md5(p):
    with open(p, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def acquire(timeout=1800):
    t0 = time.time()
    while True:
        try:
            fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, ('v226doc pid=%d %s\n' % (os.getpid(),
                                                   time.strftime('%Y-%m-%d %H:%M:%S'))
                          ).encode('ascii'))
            os.close(fd)
            return time.time() - t0
        except FileExistsError:
            if time.time() - t0 > timeout:
                raise SystemExit('抢锁超时 %ds（%s 一直被占）' % (timeout, LOCK))
            time.sleep(3)


def release():
    try:
        os.remove(LOCK)
    except FileNotFoundError:
        pass


def main():
    waited = acquire()
    before = {p: md5(os.path.join(ROOT, p)) for p in WATCH}
    lines = []
    try:
        lines.append('== v226-pxbatch 门禁重跑（持 build/.gate.lock，等锁 %.1fs）==' % waited)
        lines.append('时间 = %s' % time.strftime('%Y-%m-%d %H:%M:%S'))
        lines.append('命令 = python tools/pre_submit.py %s --base %s' % (VAR, BASE))
        lines.append('跑之前 md5：')
        for p in WATCH:
            lines.append('  %-46s %s' % (p, before[p]))
        sizes = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt',
                 'op_host/radius.cpp', 'op_kernel/CMakeLists.txt',
                 'op_kernel/radius.cpp', 'op_kernel/radius_tiling.h',
                 'op_kernel/tiling_key_radius.h']
        tot = sum(os.path.getsize(os.path.join(ROOT, VAR, f)) for f in sizes)
        lines.append('8 个上传文件字节和（本脚本现场算）= %d B' % tot)
        lines.append('')
        p = subprocess.run([sys.executable, 'tools/pre_submit.py', VAR, '--base', BASE],
                           cwd=ROOT, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        out = (p.stdout or '') + (p.stderr or '')
        lines.append('---- stdout/stderr 逐字 ----')
        lines.append(out.rstrip('\n'))
        lines.append('---- 逐字结束 ----')
        lines.append('rc = %d' % p.returncode)
        after = {q: md5(os.path.join(ROOT, q)) for q in WATCH}
        drift = [q for q in WATCH if before[q] != after[q]]
        lines.append('跑之后 md5 漂移的文件 = %s' % (drift if drift else '无（工具在跑的过程中没被并发改写）'))
        lines.append('exit = %d' % p.returncode)
    finally:
        release()
        text = '\n'.join(lines) + '\n'
        with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
