# -*- coding: utf-8 -*-
"""建 ops/radius/v252-probe0gexcl = v248-probe0（单槽探针、起点 px[b]、row1 全局号）
+ **自身剔除改成题面字面的全局 `j == i`**（原来是批内局部号 `(j-xb) == (i-yb)`）。

动机：第 26 炮 `f/K = 0.35625` ⇒ 若 `K=2` 则 `f = 0.7125`（71% 的查询第 0 槽对上）。
在"起点 `px[b]`、`row1` 全局号、`<= r²`、扫描序"这些维都动不了 `f` 的前提下，
唯一还能让 29% 的查询第 0 槽错的就是**剔除基准**：
题面 L279 明写"跳过 `j == i` 的索引对"（全局号），而底座吃的是 `(j-xb) == (i-yb)`（批内局部号）。
`px[b] != py[b]` 的批里两式不同 ⇒ 我们会把自配对 `j == i` 当成合法邻居（还剔错了另一个点）⇒ 第 0 槽整条错。
⇒ 预测：读数跳到 **`0.50625`**（`f → 1`，`K=2`）；若剔除不是病灶，则仍是 `≈0.36`（`f = f₀`）。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v248-probe0'
DST = ROOT / 'ops/radius/v252-probe0gexcl'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
(DST / 'NOTES.md').unlink()

p = DST / 'op_kernel/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

subs = [
    ('if (!(ignSame && ((j + 0) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 0) == i)) {   // [v252] 全局号剔除'),
    ('if (!(ignSame && ((j + 1) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 1) == i)) {   // [v252] 全局号剔除'),
    ('if (!(ignSame && ((j + 2) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 2) == i)) {   // [v252] 全局号剔除'),
    ('if (!(ignSame && ((j + 3) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 3) == i)) {   // [v252] 全局号剔除'),
    ('if (!(ignSame && (j - xb) == (i - yb))) {', 'if (!(ignSame && j == i)) {           // [v252] 全局号剔除'),
]
for old, new in subs:
    assert txt.count(old) == 1, (old, txt.count(old))
    txt = txt.replace(old, new)
# yb 仍被 RadiusScanQuery(...) 用到，不需要 (void)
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
print('相对 v248 的 kernel diff 行数 =', len(d))
for ln in d:
    print('   ', ln)
