# -*- coding: utf-8 -*-
"""q1b：`RadiusVecGateScanHalf` 第一行 return（fp16 单批的门控臂，c3 若不在稠密臂就在这里）。"""
import hashlib
import io
import sys

sys.stdout.reconfigure(encoding="utf-8")

src = io.open("ops/radius/v592-bdknob/op_kernel/radius.cpp", encoding="utf-8").read()
A = """template <int DD>
__aicore__ inline void RadiusVecGateScanHalf(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,
                                             int64_t a0, int64_t b0, int64_t a1, int64_t b1) {
"""
assert src.count(A) == 1, src.count(A)
I = A + "    // [Q1b · 只删不增] 进 fp16 门控臂立刻返回。\n    return;\n"
out = src.replace(A, I)
io.open("build/_v549ab/probes/q1b.cpp", "w", encoding="utf-8", newline="").write(out)
print("q1b %d -> %d B md5=%s" % (len(src.encode()), len(out.encode()), hashlib.md5(out.encode()).hexdigest().upper()))
