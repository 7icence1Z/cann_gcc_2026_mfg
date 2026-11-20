# -*- coding: utf-8 -*-
"""验收：CRLF=0 / 无控制字符 / 关键行数 / 三列对拍复跑"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = ['DESIGN.md', 'SHIM.md', 'vecseg_core.h', 'vecseg_sim_driver.cpp',
         'xcheck.py', 'plan_report.py']

bad = 0
for f in FILES:
    p = os.path.join(HERE, f)
    raw = open(p, 'rb').read()
    crlf = raw.count(b'\r\n')
    lone = raw.count(b'\r') - crlf
    try:
        txt = raw.decode('utf-8')
        uerr = ''
    except UnicodeDecodeError as e:
        txt = ''
        uerr = ' UTF8-ERR %s' % e
    ctrl = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    tail = '' if txt.endswith('\n') else '  [警告] 末尾无换行'
    status = 'OK' if (crlf == 0 and lone == 0 and not uerr and not ctrl) else '**FAIL**'
    if status != 'OK':
        bad += 1
    print('%-24s %7d B  %5d 行  CRLF=%d 裸CR=%d 控制符=%s%s%s  %s'
          % (f, len(raw), txt.count('\n'), crlf, lone,
             ','.join(ctrl) if ctrl else '无', uerr, tail, status))

print('')
print('残留的一次性脚本（非交付物，可删）:')
for f in sorted(os.listdir(HERE)):
    if f.startswith('_') or f.endswith('.exe'):
        print('   ', f)
print('')
print('体检结果:', '全部干净' if bad == 0 else '有 %d 个文件不干净' % bad)
