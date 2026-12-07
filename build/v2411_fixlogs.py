# -*- coding: utf-8 -*-
"""把 PowerShell `Tee-Object` 产出的 UTF-16LE+BOM 日志转成 UTF-8（无 BOM、LF）。

⚠️ 本仓纪律：PowerShell 的 `>` / `Tee-Object` 默认写 UTF-16LE，`read` 工具与 Python
   按 UTF-8 读会一个字都认不出来（v2411 第一次就踩到）。此脚本一次性洗白。

用法： python -X utf8 -B build/v2411_fixlogs.py
"""
import io
import os

ROOT = r'D:\cann_gcc_2026_mfg'
FILES = ['v2411_lp.txt', 'v2411_suite.txt', 'v2411_byteid.txt', 'v2411_parent_lp_full.txt']

for name in FILES:
    p = os.path.join(ROOT, 'build', name)
    raw = io.open(p, 'rb').read()
    if raw[:2] == b'\xff\xfe':
        txt = raw.decode('utf-16')
        kind = 'utf-16le+bom'
    else:
        txt = raw.decode('utf-8')
        kind = 'utf-8'
    assert '\ufffd' not in txt, '%s 有替换字符' % name
    txt = txt.replace('\r\n', '\n').replace('\r', '\n')
    io.open(p, 'w', encoding='utf-8', newline='\n').write(txt)
    print('  %-28s %-14s -> utf-8 no-bom LF   %d B / %d 行' % (
        name, kind, len(txt.encode('utf-8')), txt.count('\n')))
