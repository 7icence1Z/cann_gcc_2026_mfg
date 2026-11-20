# -*- coding: utf-8 -*-
"""建 ops/radius/v251-probe0local = v248-probe0（单槽探针）+ **row1 改成批内局部号 j - xb**。

为什么：第 26 炮（`v248-probe0`，起点 `xB = ptr_x[b]`、`row1` 全局号）用例 2 读 **`0.3625`**。
按探针公式 `p = f/K + 0.00625`（`f` = "第 0 槽两元素都对"的查询占比）⇒ `f/K = 0.35625`。
**`f ≤ 1` ⇒ `K₂ ≤ 2`**（这是本夜第一次拿到 `K` 的上界）。
在 `K` 固定的前提下，本炮把 `row1` 换成局部号：
- 若 golden 的 `row1` 是局部号 ⇒ `f → 1` ⇒ 读数跳到 `1/K + 0.00625`（`K=2` 时 `0.50625`）；
- 若 golden 是全局号 ⇒ 批 ≥1 的查询全错 ⇒ `f → f₀`（批 0 的查询占比）⇒ 读数明显下降。
两种结局差一个量级，**这是本夜信噪比最高的一次语义对照**（基线 `0.00625` 不随数据变）。
"""
import difflib
import hashlib
import shutil
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SRC = ROOT / 'ops/radius/v248-probe0'
DST = ROOT / 'ops/radius/v251-probe0local'

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)
(DST / 'NOTES.md').unlink()

p = DST / 'op_kernel/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

pairs = [
    ('                    o0[slot + cnt] = i;\n', None),
]
subs = [
    ('o1[slot + cnt] = j + 0;', 'o1[slot + cnt] = j + 0 - xb;   // [v251] 批内局部号'),
    ('o1[slot + cnt] = j + 1;', 'o1[slot + cnt] = j + 1 - xb;   // [v251] 局部号'),
    ('o1[slot + cnt] = j + 2;', 'o1[slot + cnt] = j + 2 - xb;   // [v251] 局部号'),
    ('o1[slot + cnt] = j + 3;', 'o1[slot + cnt] = j + 3 - xb;   // [v251] 局部号'),
    ('o1[slot + cnt] = j;', 'o1[slot + cnt] = j - xb;           // [v251] 局部号'),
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
b = txt.split('\n')
d = [ln for ln in difflib.unified_diff(a, b, lineterm='') if ln[:1] in '+-' and ln[:3] not in ('+++', '---')]
print('相对 v248 的 kernel diff 行数 =', len(d))
for ln in d:
    print('   ', ln)
