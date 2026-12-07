# -*- coding: utf-8 -*-
"""生成 p572g：只看「补丁 #2 不用 __aicore__ 宏守卫」会不会改变行为。

与 p572f 的差别只有一处：Align32 不用 `__aicore__ inline`（那个 `#ifndef __aicore__` 守卫
在设备端会把整个 TU 后缀的 `__aicore__` 抹成空，属于我自己的污染），改用
`static __attribute__((always_inline)) inline`：同 TU 必有函数体、必被内联，两侧都不碰 `__aicore__`。
"""
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "pkg572")
DST = os.path.join(HERE, "pkg572g")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

# 补丁 #1：类型名拼写（与 p572f 完全一致）
k = os.path.join(DST, "op_kernel", "radius.cpp")
s = open(k, encoding="utf-8").read()
n = s.count("DataCopyPadParams pad{true, 0, 0, 0};")
assert n == 2, n
s = s.replace("DataCopyPadParams pad{true, 0, 0, 0};", "DataCopyPadExtParams<DT_X> pad{true, 0, 0, 0};")
open(k, "w", encoding="utf-8", newline="\n").write(s)
print("patch#1 sites =", n)

# 补丁 #2'：static + always_inline（不引入 __aicore__ 宏）
h = os.path.join(DST, "op_kernel", "radius_tiling.h")
t = open(h, encoding="utf-8").read()
old = "inline uint32_t Align32(uint32_t v) { return (v + 31u) & ~31u; }"
assert t.count(old) == 1
new = ("// [v572verify 对拍副本补丁 #2'] 这里**故意不用** `__aicore__`:那个词在设备端是编译器关键字、\n"
       "//   不是预处理宏,`#ifndef __aicore__` 守卫会把它定义成空,于是本 TU 之后所有 `__aicore__`\n"
       "//   属性全被抹掉(等于偷偷改了设备端语义)。改 `static __attribute__((always_inline))`:\n"
       "//   同 TU 内必有函数体(不再 undefined symbol)、且强制内联,host/device 两侧都不用碰 `__aicore__`。\n"
       "static __attribute__((always_inline)) inline uint32_t Align32(uint32_t v) { return (v + 31u) & ~31u; }")
t = t.replace(old, new)
open(h, "w", encoding="utf-8", newline="\n").write(t)
print("patch#2' ok")

import hashlib
for f in (k, h):
    b = open(f, "rb").read()
    print(hashlib.md5(b).hexdigest(), len(b), os.path.relpath(f, DST))
