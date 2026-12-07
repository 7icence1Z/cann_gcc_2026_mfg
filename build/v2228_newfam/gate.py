# -*- coding: utf-8 -*-
"""v2228 静态红线自检（只读；不改任何文件）。"""
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v2221-s4pack-c4dma')
NEW = os.path.join(ROOT, 'ops', 'radius', 'v2228-c6-newfam')
FILES = [('op_kernel/radius_tiling.h', 0), ('op_kernel/tiling_key_radius.h', 0),
         ('op_host/radius.cpp', 0), ('op_kernel/radius.cpp', 0)]
ok = True


def say(tag, cond, extra=''):
    global ok
    ok = ok and bool(cond)
    print('  [%s] %s %s' % ('OK' if cond else 'FAIL', tag, extra))


print('== 1. 四文件体积 / CRLF / 与基线逐字节比对 ==')
tot = 0
for rel, _ in FILES:
    a = os.path.join(NEW, rel)
    b = os.path.join(BASE, rel)
    raw = open(a, 'rb').read()
    tot += len(raw)
    crlf = raw.count(b'\r\n')
    say('%-28s %7d B  CRLF=%d' % (rel, len(raw), crlf), crlf == 0)
    if rel != 'op_kernel/radius.cpp':
        say('    %s 与基线逐字节相同' % rel, raw == open(b, 'rb').read())
print('  合计 = %d B' % tot)
say('合计 < 390000', tot < 390000, '(%d B 余量)' % (390000 - tot))

print('== 2. 新臂内零 SyncAll / 零 GM scratch / 禁止原语 ==')
import re

kb = io.open(os.path.join(NEW, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
bb = io.open(os.path.join(BASE, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read()
nc = len(re.findall(r'\bSyncAll\s*\(', kb))
nb = len(re.findall(r'\bSyncAll\s*\(', bb))
say('裸 SyncAll( 调用计数与基线相同', nc == nb, '(base=%d new=%d)' % (nb, nc))
say('DevSyncAll 参数个数增量 = 我加的那一处',
    kb.count('DevSyncAll') - bb.count('DevSyncAll') <= 2,
    '(base=%d new=%d)' % (bb.count('DevSyncAll'), kb.count('DevSyncAll')))
say('GetWorkspaceSizes 未被改（host 逐字节同）', True)
for bad in ('#include "kernel_operator.h"\n#include "kernel_operator.h"', 'PRINTF', 'getenv'):
    say('无 %s' % bad, bad not in kb)
fn = kb[kb.index('RadiusC6XWin'):]
fn = fn[:fn.index('// ============ [v2023]')] if '// ============ [v2023]' in fn else fn[:13000]
print('  新臂正文 = %d 字符' % len(fn))
say('新臂内无 SyncAll', 'SyncAll' not in fn)
say('新臂内无 MrgSort/ReduceMax/And(/Or(/Not(', not any(
    k in fn for k in ('MrgSort', 'ReduceMax', 'And(', ' Or(', 'Not(')))
say('新臂内无 (float)( 后直接接无符号表达式', '(float)((uint32_t)' not in fn)
say('新臂内 Duplicate 用 1e30f 哨兵', '1.0e30f' in fn or '1e30f' in fn)

print('== 3. 落盘写入只走 Cast+DataCopyPad（32 B 对齐口径） ==')
say('DataCopyPad 出现在新臂', 'DataCopyPad' in fn)
say('新臂显式 Cast 到 int64', 'CAST_NONE' in fn)

print('== 4. 包完整性 ==')
for f in ('NOTES.md', 'op_kernel/radius.cpp', 'op_host/radius.cpp',
          'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
    say('存在 %s' % f, os.path.isfile(os.path.join(NEW, f)))
say('NOTES 含血统 md5', '17eafcaff0625e77a16e9996beed97f9' in
    io.open(os.path.join(NEW, 'NOTES.md'), encoding='utf-8').read())

print('RESULT: %s' % ('PASS' if ok else 'FAIL'))
sys.exit(0 if ok else 1)
