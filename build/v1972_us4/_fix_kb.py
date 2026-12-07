# -*- coding: utf-8 -*-
"""把两处**继承自 v1965 的旧 UB 峰值注释**改成实算值。

算一遍（与生成文件里的 `constexpr` 逐项同式）：
  Direct : oYB = oO1 + 8192 = 144 128，uEnd = oYB + 4096 = 148 224 B = 144.75 KB
  Seg    : 同上（多两块 8 448 B 旋转表，但少两块 8 KB 恒等表，正好抵消）
v1965 原文写「峰值 120 KB」「uEnd = 145.5 KB」都是它自己更早版本的旧值（它的布局里 oRIX/oRIXF 还不存在）。
本包 UB 表变了，注释必须跟着变，否则评审照抄会得上错数。
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = r'build/v1972_us4/build_pkg.py'
t = io.open(P, encoding='utf-8', newline='').read()

REPL = [
    ('    // 静态 UB 布局（全部 256 B 对齐，峰值 120 KB <= 188 KB）',
     '    // 静态 UB 布局（全部 256 B 对齐，峰值 **148 224 B = 144.75 KB** <= 188 KB）'),
    ('    // 静态 UB 布局（全 256 B 对齐；本例 uEnd = 145.5 KB <= 188 KB）',
     '    // 静态 UB 布局（全 256 B 对齐；uEnd = **148 224 B = 144.75 KB** <= 188 KB）'),
]
for old, new in REPL:
    n = t.count(old)
    assert n == 1, (old, n)
    t = t.replace(old, new, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('OK: 两处 UB 峰值注释改成 144.75 KB')
