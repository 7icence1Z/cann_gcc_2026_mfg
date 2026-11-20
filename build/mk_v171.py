# -*- coding: utf-8 -*-
"""从 v115 派生 v171-gattr：后缀窗 + **门控的全局剔除**（题面 L254 字面口径）。

v115 的剔除是批内比较：`(j - xb) == (i - yb)`，只有同批同序号才剔。
题面 L254 明写按**全局**序号剔除（j == i）。这一格（suffix + 门控全局剔除）此前从未发过：
  已发：v169 = full + 全局剔除（0.50625）；v115 = suffix + 局部剔除（0.70）
所以本炮是 2×2 表里唯一空格，且改一行就能精确落到语义矩阵的 `suffix-attr-global-scan`。
"""
import io
import os
import shutil
import sys

SRC = "ops/radius/v115-suffixlocal"
DST = "ops/radius/v171-gattr"

if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
    print("已复制 %s -> %s" % (SRC, DST))
else:
    print("目标已存在，只改代码：", DST)

P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
before = s

# 4 点展开 + 尾巴，共 5 处：批内比较 -> 全局比较
subs = [
    ("((j + 0) - xb) == (i - yb)", "(j + 0) == i"),
    ("((j + 1) - xb) == (i - yb)", "(j + 1) == i"),
    ("((j + 2) - xb) == (i - yb)", "(j + 2) == i"),
    ("((j + 3) - xb) == (i - yb)", "(j + 3) == i"),
    ("(j - xb) == (i - yb)", "j == i"),
]
for old, new in subs:
    n = s.count(old)
    if n != 1:
        sys.exit("FAIL: %r 出现 %d 次（应为 1）" % (old, n))
    s = s.replace(old, new)

assert s != before
assert s.count("ignSame &&") == 5, "门控处数应仍为 5，实际 %d" % s.count("ignSame &&")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("radius.cpp: 5 处剔除全部改为全局序号比较（门控 ignSame 不变）")
print("  残留批内比较:", s.count("(j - xb) == (i - yb)") + s.count("(j + 0) - xb"))
