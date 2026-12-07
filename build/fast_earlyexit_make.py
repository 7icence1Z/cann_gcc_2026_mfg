# -*- coding: utf-8 -*-
"""生成 ops/radius/v434-kstop：从 v373-ntab 整目录复制，只替换 op_kernel/radius.cpp 的
RadiusGridScan 逐查询循环体（基线 L1141–L1193）为 build/fast_earlyexit_block.txt。

用法： python -X utf8 -B build/fast_earlyexit_make.py
"""
import hashlib
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v373-ntab')
DST = os.path.join(ROOT, 'ops', 'radius', 'v434-kstop')
BLK = os.path.join(HERE, 'fast_earlyexit_block.txt')
REL = os.path.join('op_kernel', 'radius.cpp')
BASE_MD5 = '7CB9B829557423C8F0D011D845853ACA'
# 基线里被替换的行区间（1-based，闭区间）
L0, L1 = 1141, 1193

def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest().upper()

assert md5(os.path.join(SRC, REL)) == BASE_MD5, '基线 md5 不符，拒绝生成'
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

with io.open(os.path.join(SRC, REL), encoding='utf-8', newline='') as f:
    lines = f.read().split('\n')
with io.open(BLK, encoding='utf-8', newline='') as f:
    blk = f.read().rstrip('\n').split('\n')

# 锚点自检：区间首尾必须正是逐查询循环的开头与闭合
assert lines[L0 - 1].strip().startswith('for (int64_t q = 0; q < nq; ++q)'), lines[L0 - 1]
assert lines[L1 - 1].strip() == '}', lines[L1 - 1]
assert lines[L1].strip().startswith('PipeBarrier<PIPE_V>'), lines[L1]

out = lines[:L0 - 1] + blk + lines[L1:]
p = os.path.join(DST, REL)
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write('\n'.join(out))
print('written: %s  (%d -> %d 行)' % (p, len(lines), len(out)))
print('新 md5: %s' % md5(p))
