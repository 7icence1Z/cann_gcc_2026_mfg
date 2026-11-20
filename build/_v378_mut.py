# -*- coding: utf-8 -*-
"""v378 变异非空证明：让 DD==2 臂的快路**真的算错**，suite 必须转红。

为什么不能只把门控改成 false：DD==2 臂被跳过 ⇒ 回落到标量链（= A 列口径）
⇒ A==B 仍然全绿 ⇒ 证明是空的。所以变异要打在快路的语义上：
把 DD==2 臂的命中循环起点 0 改成 1（漏掉第一个命中）。

用法： python -B build\_v378_mut.py
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = r'D:\cann_gcc_2026_mfg'
SRC = os.path.join(ROOT, 'ops', 'radius', 'v378-x0cut2')
DST = os.path.join(ROOT, 'ops', 'radius', 'v378-mut')
if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

P = os.path.join(DST, 'op_kernel', 'radius.cpp')
t = io.open(P, encoding='utf-8', newline='').read()
needle = 'for (int64_t r = 0; r < nh && cntq < kk; ++r) {'
mut = 'for (int64_t r = 1; r < nh && cntq < kk; ++r) {'
n = t.count(needle)
assert n == 3, '\u547d\u4e2d %d \u6b21\uff08\u5e94\u4e3a 3\uff1aL1216 DD==3 \u81c2 / L1273 DD==2 \u81c2 / L1323 \u53e6\u4e00\u5904 DD==3\uff09' % n
# 只改第 2 处（= DD==2 臂里的那一个）
i = t.find(needle)
i = t.find(needle, i + 1)
t = t[:i] + mut + t[i + len(needle):]
assert t.count(needle) == 2 and t.count(mut) == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('\u53d8\u5f02\u5df2\u5199\u5165 ops/radius/v378-mut\uff08\u7b2c 2 \u5904 = DD==2 \u81c2\uff0c\u547d\u4e2d\u5faa\u73af\u8d77\u70b9 0->1\uff09')
