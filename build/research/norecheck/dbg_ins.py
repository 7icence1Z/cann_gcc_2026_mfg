# -*- coding: utf-8 -*-
"""临时：往 v340 的 probe 2 里插诊断打印（用完必须重跑 mk_v340.py 复原）。"""
import io
import sys

P = "../.."  # unused
p = "D:/cann_gcc_2026_mfg/ops/radius/v340-gridgm/op_kernel/radius.cpp"
s = io.open(p, "r", encoding="utf-8").read()
old = "        if (!ok) { return false; }"
dbg = (
    "        if (!ok) {\n"
    "            for (uint32_t q0 = 0; q0 < 8u; ++q0) {\n"
    "                printf(\"[pr] e=%u c0=%g c1=%g x0=%g x1=%g\\n\", q0,\n"
    "                       (double)c0.GetValue(q0), (double)c1.GetValue(q0),\n"
    "                       (double)xgp[q0 * (uint32_t)DD],\n"
    "                       (double)xgp[q0 * (uint32_t)DD + 1u]);\n"
    "            }\n"
    "        }\n"
    "        if (!ok) { return false; }"
)
assert s.count(old) == 1
io.open(p, "w", encoding="utf-8", newline="\n").write(s.replace(old, dbg))
print("dbg inserted")
