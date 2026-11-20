# -*- coding: utf-8 -*-
"""建 ops/radius/v253-gexcl = v218-wrapscan（**不带探针**，完整 K）+ 题面字面的门控全局号剔除 `j == i`。

这是"池拉满（环绕）+ 顺序从 px[b] + row1 全局号 + 剔除按题面 L279 用全局号"这一格
（`wrap-attr-global-scan`）的**完整包**，至今只在探针包（v252，kcap=1）上打过。
单变量 vs v218：只有 5 行剔除。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v218-wrapscan'
DST = ROOT / 'ops/radius/v253-gexcl'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
(DST / 'NOTES.md').unlink()

p = DST / 'op_kernel/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

subs = [
    ('if (!(ignSame && ((j + 0) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 0) == i)) {   // [v253] 全局号剔除（题面 L279）'),
    ('if (!(ignSame && ((j + 1) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 1) == i)) {   // [v253] 全局号剔除（题面 L279）'),
    ('if (!(ignSame && ((j + 2) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 2) == i)) {   // [v253] 全局号剔除（题面 L279）'),
    ('if (!(ignSame && ((j + 3) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 3) == i)) {   // [v253] 全局号剔除（题面 L279）'),
    ('if (!(ignSame && (j - xb) == (i - yb))) {', 'if (!(ignSame && j == i)) {           // [v253] 全局号剔除（题面 L279）'),
]
for old, new in subs:
    assert txt.count(old) == 1, (old, txt.count(old))
    txt = txt.replace(old, new)
p.write_bytes(txt.encode('utf-8'))
assert p.read_bytes().count(b'\r\n') == 0


def md5(x):
    return hashlib.md5(Path(x).read_bytes()).hexdigest().upper()


for f in ('op_kernel/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
          'op_host/radius.cpp'):
    print('%-30s md5 = %s  %d B' % (f, md5(DST / f), (DST / f).stat().st_size))
a = (SRC / 'op_kernel/radius.cpp').read_bytes().decode('utf-8').split('\n')
d = [ln for ln in difflib.unified_diff(a, txt.split('\n'), lineterm='')
     if ln[:1] in '+-' and ln[:3] not in ('+++', '---')]
print('kernel diff 行数 =', len(d))
