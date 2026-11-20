# -*- coding: utf-8 -*-
"""v379 变异体：建 ops/radius/v379m1-gateoff 与 v379m2-badpay（evidence only, no NOTES => 不进台账）"""
import pathlib, shutil

SRC = pathlib.Path('ops/radius/v379-p6gate')
s = (SRC / 'op_kernel/radius.cpp').read_text(encoding='utf-8')
assert '\r\n' not in s

# ---- M1: 新臂门恒 false（fail-closed，跑的是 v378 原样路径） ----
m1 = s.replace(
    'const bool p6Dma = (kk >= 64) && (kk <= (int64_t)P6_TCH) && ((kk & 7) == 0);',
    'const bool p6Dma = false;  // [M1 变异体] 门恒 false')
assert m1 != s
d1 = pathlib.Path('ops/radius/v379m1-gateoff')
if d1.exists():
    shutil.rmtree(d1)
shutil.copytree(SRC, d1)
(d1 / 'op_kernel/radius.cpp').write_bytes(m1.encode('utf-8'))

# ---- M2: 载荷投毒：tb2 空槽填 -2（若 DMA 臂真跑，结果必变）----
old = 'tb2.SetValue((uint32_t)t, (int64_t)-1);'
assert old in s
m2 = s.replace(old, 'tb2.SetValue((uint32_t)t, (int64_t)-2);', 1)
d2 = pathlib.Path('ops/radius/v379m2-badpay')
if d2.exists():
    shutil.rmtree(d2)
shutil.copytree(SRC, d2)
(d2 / 'op_kernel/radius.cpp').write_bytes(m2.encode('utf-8'))

for d in (d1, d2):
    t = (d / 'op_kernel/radius.cpp').read_text(encoding='utf-8')
    print(d.name, len(t.encode('utf-8')), 'B  CRLF=', t.count('\r\n'))
