# -*- coding: utf-8 -*-
"""本包的四件上传体检（不是常设门禁）：
  ① 四文件 LF-only（CRLF == 0 且裸 CR == 0）
  ② 四文件合计 < 390 KB（真机 404 KB ⇒ 全 8 格编译超时）
  ③ 无 `(float)(<无符号表达式>)`（AICore 禁 unsigned<->float 强转，见 AGENTS §4 第 7 条）
  ④ 三个"不许动"的文件与血统包逐字节相同
"""
import io
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v1975-all8-breakthrough'
BASE = 'v1972-us4-turbo'
FILES = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
FROZEN = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']

bad = 0
tot = 0
print('== ① / ② 四件上传 ==')
for f in FILES:
    p = os.path.join(ROOT, 'ops', 'radius', PKG, f)
    b = io.open(p, 'rb').read()
    tot += len(b)
    crlf = b.count(b'\r\n')
    cr = b.count(b'\r') - crlf
    ok = (crlf == 0 and cr == 0)
    bad += 0 if ok else 1
    print('  %-32s %7d B  CRLF=%d bareCR=%d  %s' % (f, len(b), crlf, cr, 'OK' if ok else 'FAIL'))
print('  total %d B = %.1f KB  (limit 390 KB)  %s'
      % (tot, tot / 1024.0, 'OK' if tot < 390 * 1024 else 'FAIL'))
bad += 0 if tot < 390 * 1024 else 1

print('== ③ (float)(...) 逐个核对 ==')
src = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'),
              encoding='utf-8').read()
lines = src.split('\n')
# AICore 禁的是"无符号中间量直接转浮点"；安全写法 = 显式经过 (int32_t)/(int64_t) 中转。
pat = re.compile(r'\(float\)\(([^)]{0,60})\)')
n_bare = 0
for i, l in enumerate(lines, 1):
    code = l.split('//')[0]          # 只查代码段（注释里的示例不算）
    for m in pat.finditer(code):
        arg = m.group(1)
        first = arg.strip().split(' ')[0].split('*')[0].strip()
        safe = arg.lstrip().startswith(('int32_t', 'int64_t', 'int', 'float', '(int'))
        if not safe:
            n_bare += 1
            print('  line %-5d %s' % (i, m.group(0)[:90]))
print('  未带整型中转的 (float)(...) 共 %d 处（须为 0）' % n_bare)
bad += 0 if n_bare == 0 else 1

print('== ④ 三件冻结文件与血统包逐字节相同 ==')
for f in FROZEN:
    a = io.open(os.path.join(ROOT, 'ops', 'radius', BASE, f), 'rb').read()
    b = io.open(os.path.join(ROOT, 'ops', 'radius', PKG, f), 'rb').read()
    same = (a == b)
    bad += 0 if same else 1
    print('  %-32s %s (%d B)' % (f, 'IDENTICAL' if same else 'DIFF', len(b)))

print('')
print('RESULT: %s' % ('UPLOAD OK' if bad == 0 else 'FAIL(%d)' % bad))
sys.exit(0 if bad == 0 else 1)
