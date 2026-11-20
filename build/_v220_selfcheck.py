# -*- coding: utf-8 -*-
"""Final self-check for ops/radius/v220-fulllocal (no writes to the package)."""
import hashlib
import io
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join('ops', 'radius', 'v220-fulllocal')


def read(rel, binary=False):
    p = os.path.join(ROOT, rel)
    if binary:
        return open(p, 'rb').read()
    return io.open(p, 'r', encoding='utf-8', newline='').read().replace('\r\n', '\n')


ok = True


def check(cond, msg):
    global ok
    print(('  PASS  ' if cond else '  FAIL  ') + msg)
    if not cond:
        ok = False


notes = read(PKG + '/NOTES.md')
kb = read(PKG + '/op_kernel/radius.cpp', binary=True)
gate = read('build/_v220_gate.log')

print('[1] kernel facts')
kmd5 = hashlib.md5(kb).hexdigest()
check(kmd5 == '24d7d17ed5cf387d2d2e713a70c3afac', 'kernel md5 = %s' % kmd5)
check(len(kb) == 15087, 'kernel bytes = %d' % len(kb))
check(kb.count(b'\n') == 327, 'kernel lines = %d' % kb.count(b'\n'))
check(b'\r' not in kb, 'kernel has no CR at all')
check(kmd5 in notes, 'NOTES quotes the real kernel md5')
check('15087' in notes and '327' in notes, 'NOTES quotes real bytes/lines')

print('[2] NOTES structure')
for sec in ('## §1 设计', '## §2 与底座', '## §3 校验和', '## §4 门禁输出'):
    check(sec in notes, 'has %r' % sec)
check('§5' not in notes, 'no §5 (as instructed)')
ctrl = [c for c in notes if ord(c) < 0x20 and c not in '\n\t']
check(not ctrl, 'NOTES has no control chars')
check(notes.endswith('\n') and not notes.endswith('\n\n'), 'NOTES ends with exactly one LF')

print('[3] §4 block == gate log (byte level)')
i = notes.find('**stdout 逐字**')
j = notes.find('```', notes.find('```', i) + 3)   # opening fence after the label
block_start = notes.find('```\n', i) + 4
block_end = notes.find('```', block_start)
embedded = notes[block_start:block_end]
check(embedded == gate, 'embedded gate block is byte-identical to build/_v220_gate.log')
check('RESULT: PASS 可以提交' in embedded, 'gate says RESULT: PASS 可以提交')
check('实现语义 = full-attrlocal-local-scan' in embedded, 'gate S6 line present')

print('[4] §2 diff block == git output (byte level)')
m = re.search(r'\*\*stdout 原文（共 (\d+) 个 hunk，(\d+) 行）\*\*：\n\n```\n(.*?)\n```\n', notes, re.S)
check(m is not None, 'diff block found with meta line')
if m:
    check(m.group(1) == '15', 'hunk count in NOTES = %s' % m.group(1))
    p = subprocess.run(['git', 'diff', '--no-index', '--unified=0',
                        'ops/radius/v115-suffixlocal/op_kernel/radius.cpp',
                        'ops/radius/v220-fulllocal/op_kernel/radius.cpp'],
                       cwd=ROOT, capture_output=True)
    real = p.stdout.decode('utf-8').rstrip('\n')
    check(m.group(3) == real, 'embedded diff is byte-identical to git output')
    check(real.count('\n@@ ') + real.startswith('@@ ') == 15, 'real hunk count = 15')

print('[5] file table')
files = ['CMakeLists.txt', 'README.md', 'op_host/CMakeLists.txt', 'op_host/radius.cpp',
         'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
         'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
total = 0
for rel in files:
    b = read(PKG + '/' + rel, binary=True)
    total += len(b)
    if rel != 'op_kernel/radius.cpp':
        same = b == read('ops/radius/v115-suffixlocal/' + rel, binary=True)
        check(same and hashlib.md5(b).hexdigest() in notes,
              '%-32s byte-identical to v115, md5 quoted' % rel)
check(total == 24222, '8 files total = %d B' % total)

print('[6] radius_ref.py untouched')
r = read('tools/radius_ref.py', binary=True)
check(hashlib.md5(r).hexdigest() == '3a8af7eacbe3d9f1248ad33abd39b9f9',
      'radius_ref.py md5 = %s' % hashlib.md5(r).hexdigest())

print('\nRESULT: ' + ('ALL PASS' if ok else 'FAIL'))
sys.exit(0 if ok else 1)
