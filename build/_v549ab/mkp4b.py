# -*- coding: utf-8 -*-
"""p4b：`__global__ radius()` 第一行 return（**连 tiling DMA 都不做**）⇒ 与 p4（Process 第一行 return）
   相减 = KERNEL_TASK_TYPE 声明 + REGISTER_TILING + GET_TILING_DATA(1562 B GM->UB) + Init + SetTiling 的单价。"""
import hashlib
import io
import sys

sys.stdout.reconfigure(encoding="utf-8")

src = io.open("ops/radius/v592-bdknob/op_kernel/radius.cpp", encoding="utf-8").read()
A = "                                 GM_ADDR workspace, GM_ADDR tiling) {\n"
assert src.count(A) == 1, src.count(A)
I = (
    A
    + "    // [P4b] 连 tiling DMA 都不做：整个核函数第一行返回（地板的最底端）。\n"
    + "    return;\n"
)
out = src.replace(A, I)
io.open("build/_v549ab/probes/p4b.cpp", "w", encoding="utf-8", newline="").write(out)
print("p4b %d -> %d B md5=%s" % (len(src.encode()), len(out.encode()), hashlib.md5(out.encode()).hexdigest().upper()))
