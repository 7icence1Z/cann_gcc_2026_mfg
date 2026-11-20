# -*- coding: utf-8 -*-
"""v51 = v22 逐位相同的复现包，只加一行注释改变包哈希。"""
import shutil
from pathlib import Path

d = Path('ops/radius/v51-v22repeat')
src = Path('ops/radius/v22')
notes = (d / 'NOTES.md')
keep = notes.read_text(encoding='utf-8') if notes.exists() else None
if d.exists():
    shutil.rmtree(d)
shutil.copytree(src, d)
k = d / 'op_kernel' / 'radius.cpp'
s = k.read_text(encoding='utf-8')
s = ('// [v51] 与 v22 逐位相同的复现包（仅本行注释改变包哈希，用于验证判题数据是否逐次确定）\n' + s)
k.write_text(s, encoding='utf-8', newline='\n')
if keep:
    notes.write_text(keep, encoding='utf-8', newline='\n')
print('v51 ready')
