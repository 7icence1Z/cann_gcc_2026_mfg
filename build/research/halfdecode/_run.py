# -*- coding: utf-8 -*-
"""以 UTF-8 子进程环境跑一条命令，把 stdout+stderr 原样（UTF-8 字节）写进 log。

Windows 上 `python ... > log` 走 PowerShell 会写成 UTF-16，而 pre_submit 内部用
`encoding='utf-8', errors='replace'` 解子进程输出 ⇒ 必须给子进程也强制 UTF-8
(PYTHONIOENCODING/PYTHONUTF8)，否则中文汇总会变成 U+FFFD、S6 的正则匹配不上。

用法:
    python -B build/research/halfdecode/_run.py <log> <cmd> [args...]
"""
import os
import subprocess
import sys


def main():
    log = sys.argv[1]
    cmd = sys.argv[2:]
    env = dict(os.environ)
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    p = subprocess.run(cmd, capture_output=True, env=env)
    data = p.stdout + p.stderr
    with open(log, 'wb') as f:
        f.write(data)
    txt = data.decode('utf-8', 'replace')
    print('rc=%d bytes=%d log=%s' % (p.returncode, len(data), log))
    for ln in txt.splitlines()[-8:]:
        print('  ' + ln.encode('ascii', 'backslashreplace').decode())
    return p.returncode


if __name__ == '__main__':
    sys.exit(main())
