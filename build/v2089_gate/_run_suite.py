# -*- coding: utf-8 -*-
"""跑冻结的 `build/_suite_vec.py` 并把 stdout/stderr 收成 UTF-8 日志（Windows 控制台编码会毁中文）。"""
import io
import subprocess
import sys

pkg = sys.argv[1]
out = sys.argv[2]
p = subprocess.run([sys.executable, '-X', 'utf8', '-B', 'build/_suite_vec.py', pkg],
                   capture_output=True, text=True, encoding='utf-8', errors='replace',
                   cwd=r'D:\cann_gcc_2026_mfg')
txt = (p.stdout or '') + '\n----- stderr -----\n' + (p.stderr or '')
with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('rc=%d  bytes=%d' % (p.returncode, len(txt)))
