# -*- coding: utf-8 -*-
"""v246 第二处修正：把自剔除基准从 `（j-xb)==(i-yb)`（attrlocal）改成 `j==i`（attr，题面 L279 字面）。

原因：语义格 `wrap-equalbatch-global-scan` 的 excl='attr'（radius_ref.py L397-399），
而 v218 底座用的是 attrlocal ⇒ 门禁 S6 差 31 个元素。改动范围与可观测性见 NOTES §1.2。
"""
import difflib
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
p = ROOT / 'ops/radius/v246-equalbatch/op_kernel/radius.cpp'
txt = p.read_bytes().decode('utf-8')
assert '\r\n' not in txt

pairs = [
    ('if (!(ignSame && ((j + 0) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 0) == i)) {'),
    ('if (!(ignSame && ((j + 1) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 1) == i)) {'),
    ('if (!(ignSame && ((j + 2) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 2) == i)) {'),
    ('if (!(ignSame && ((j + 3) - xb) == (i - yb))) {', 'if (!(ignSame && (j + 3) == i)) {'),
    ('if (!(ignSame && (j - xb) == (i - yb))) {', 'if (!(ignSame && j == i)) {'),
]
for a, b in pairs:
    assert txt.count(a) == 1, (a, txt.count(a))
    txt = txt.replace(a, b)
assert '(i - yb)' not in txt

# 注释同步：说明本包的自剔除基准 = 题面字面（全局 j == i）
txt = txt.replace('//   落批越界（b >= bx）的处理、起点 xb = px[b]、剔除原点 yb = py[b]、环绕扫描、',
                  '//   落批越界（b >= bx）的处理、起点 xb = px[b]、环绕扫描、')
txt += """
// [v246] 自剔除基准说明：本包用题面 L279 的字面口径 `j == i`（语义格 excl='attr'），
//   v218 底座用的是批内号口径 `(j - xb) == (i - yb)`（excl='attrlocal'）。
//   后者是 [v21] 的猜测，且只在 `ignore_same_index == 1` 且 `ptr_x != ptr_y` 时才与前者不同；
//   实测上它的影响恒 <= 1 个槽（v169 0.50625 vs v185 0.50，差 0.00625）。
//   本包为了与语义格 `wrap-equalbatch-global-scan` 逐元素全等（门禁 S6 硬要求），采用字面口径。
"""
p.write_bytes(txt.encode('utf-8'))
assert p.read_bytes().count(b'\r\n') == 0

import hashlib  # noqa: E402

print('kernel md5 =', hashlib.md5(p.read_bytes()).hexdigest().upper(), p.stat().st_size, 'B')
base = ROOT / 'ops/radius/v218-wrapscan/op_kernel/radius.cpp'
a = base.read_bytes().decode('utf-8').split('\n')
b = txt.split('\n')
d = [l for l in difflib.unified_diff(a, b, lineterm='') if l[:1] in '+-' and l[:3] not in ('+++', '---')]
print('相对 v218 unified diff 行数 =', len(d))
