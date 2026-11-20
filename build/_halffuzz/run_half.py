#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/run_half.py —— 编译 + 运行 half.cpp，产出 half_out.txt（严格 LF）。

为什么不用 PowerShell 的 `>` 重定向：PowerShell 7 把原生命令的 stdout 当文本处理，
实测写出的是 **UTF-16LE + CRLF**（b'\\xff\\xfe0\\x000\\x00...'），既不是 ASCII 也不是 LF。
这里用 subprocess 直接把 stdout 落成二进制文件，字节完全由 C++ 的 printf "\\n" 决定。

复算：
    python build/_halffuzz/run_half.py
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'half.cpp')
EXE = os.path.join(HERE, 'half.exe')
OUT = os.path.join(HERE, 'half_out.txt')
ERR = os.path.join(HERE, 'half_stderr.txt')

CC = ['g++', '-O2', '-std=c++17', '-Wall', '-Wextra', '-o', EXE, SRC]

print('[1/3] compile:', ' '.join(CC))
r = subprocess.run(CC, capture_output=True, text=True)
print('      exit =', r.returncode)
if r.stdout.strip():
    print('      stdout:', r.stdout.strip())
if r.stderr.strip():
    print('      stderr:', r.stderr.strip())
if r.returncode != 0:
    sys.exit('compile failed')

print('[2/3] run:', EXE, '> half_out.txt')
with open(OUT, 'wb') as fo:
    p = subprocess.run([EXE], stdout=fo, stderr=subprocess.PIPE)
raw_err = p.stderr
with open(ERR, 'wb') as fe:
    fe.write(raw_err)
print('      exit =', p.returncode, '| stderr =', raw_err.decode('ascii', 'replace').strip())

print('[3/3] verify shape / line endings')
data = open(OUT, 'rb').read()
n_crlf = data.count(b'\r\n')
n_lf = data.count(b'\n')
lines = data.split(b'\n')
if lines and lines[-1] == b'':
    lines.pop()
print('      bytes = %d  lines = %d  CRLF = %d  bare-LF = %d' % (len(data), len(lines), n_crlf, n_lf))
ok = True
if len(lines) != 65536:
    print('      FAIL: expected 65536 lines'); ok = False
if n_crlf != 0:
    print('      FAIL: CRLF present'); ok = False
if not data.isascii():
    print('      FAIL: non-ASCII bytes'); ok = False
bad = [ln for ln in lines if len(ln) != 13 or ln[4:5] != b' ']
if bad:
    print('      FAIL: %d malformed lines, e.g. %r' % (len(bad), bad[:3])); ok = False
# 顺序与唯一性
bits = [int(ln[:4], 16) for ln in lines]
if bits != list(range(65536)):
    print('      FAIL: bits column is not 0x0000..0xffff in order'); ok = False
print('      RESULT:', 'OK' if ok else 'FAIL')
sys.exit(0 if ok else 1)
