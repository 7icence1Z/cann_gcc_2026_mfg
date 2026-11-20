# -*- coding: utf-8 -*-
"""给 radius_ref 补「门控局部剔除」两格，并把对账工具接到 ref_api。"""
import io
import sys


def rd(p):
    return io.open(p, encoding="utf-8").read()


def wr(p, s):
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)


P = "tools/radius_ref.py"
s = rd(P)
before = s

# 1) EXCLS 增加 attrlocal
old = "EXCLS = ('none', 'global', 'local', 'attr')  # 'attr' is a documented extension"
new = ("EXCLS = ('none', 'global', 'local', 'attr', 'attrlocal')\n"
       "# 'attr'      : 扩展 —— 门控的**全局**剔除（ignore_same 真才剔 j == i）\n"
       "# 'attrlocal' : 扩展 —— 门控的**批内局部**剔除（ignore_same 真才剔 (j-px[b])==(i-py[b])）\n"
       "#   2026-11-17 补：实测最佳包 v115 的语义正是 attrlocal + jframe=global；\n"
       "#   矩阵此前缺这一格，导致 S6 拿最近邻 attr(全局) 比，把基线判成\"差 31 元素\"误报 FAIL。")
assert s.count(old) == 1, "EXCLS"
s = s.replace(old, new)

# 2) 两处展开逻辑都要补（golden 与暴力参考实现），否则交叉验证会不一致
old = "    if excl == 'attr':\n        excl = 'global' if case.ignore_same else 'none'\n"
new = ("    if excl == 'attr':\n        excl = 'global' if case.ignore_same else 'none'\n"
       "    elif excl == 'attrlocal':\n        excl = 'local' if case.ignore_same else 'none'\n")
n = s.count(old)
assert n == 2, "attr 展开处应为 2 处，实际 %d" % n
s = s.replace(old, new)

# 3) 矩阵补 6 格：每个窗口 × 每个 jframe
old = """    for window in WINDOWS:
        cells.append(dict(name=f'{window}-attr-global-scan', window=window,
                          excl='attr', jframe='global', order='scan',
                          beyond='empty', fill=FILL))
    return cells"""
new = """    for window in WINDOWS:
        cells.append(dict(name=f'{window}-attr-global-scan', window=window,
                          excl='attr', jframe='global', order='scan',
                          beyond='empty', fill=FILL))
        for jframe in JFRAMES:
            cells.append(dict(name=f'{window}-attrlocal-{jframe}-scan', window=window,
                              excl='attrlocal', jframe=jframe, order='scan',
                              beyond='empty', fill=FILL))
    return cells"""
assert s.count(old) == 1, "matrix"
s = s.replace(old, new)

# 4) 结构自检：门控格不算正交网格
old = "            if c['order'] == 'scan' and c['excl'] != 'attr'}"
new = "            if c['order'] == 'scan' and c['excl'] not in ('attr', 'attrlocal')}"
assert s.count(old) == 1, "structure-check"
s = s.replace(old, new)

assert s != before
wr(P, s)
print("radius_ref.py: 已补 attrlocal（41 -> 47 格）")

# 5) 两个对账工具改走适配器
for P2 in ("build/cell_probe.py", "tools/cell_diff.py"):
    t = rd(P2)
    if "radius_ref" not in t:
        print("  跳过", P2)
        continue
    t = t.replace('"tools", "radius_ref.py"', '"tools", "ref_api.py"')
    t = t.replace("'radius_ref'", "'ref_api'").replace('"radius_ref"', '"ref_api"')
    wr(P2, t)
    print("  %s -> ref_api" % P2)
