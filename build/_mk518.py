# -*- coding: utf-8 -*-
"""建 v518-f2merge2x：把 v511 的 F2「归并 + 落槽」段原样跑两遍（输出幂等，只多花一遍时间）。
唯一变量 = 一个 rep 循环（2 次），用于测出归并段在 c4 里的真实份额 + 判定 c4 是否真的走 F2 臂。"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v518-f2merge2x")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

k = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(k, encoding="utf-8", newline="").read()
orig = s

# ---- 打开 rep 循环（在 wo2 之后、三路游标初始化之前）----
old_open = (
    "            const uint32_t wo2 = (uint32_t)((oMK + 2u * LV_RUN) / 4u);\n"
    "            int64_t wb0 = 0, bt0 = 0, wb1 = 0, bt1 = 0, wb2 = 0, bt2 = 0;\n"
)
new_open = (
    "            const uint32_t wo2 = (uint32_t)((oMK + 2u * LV_RUN) / 4u);\n"
    "            // ===== [v518 · 本包唯一变量] 归并+落槽段原样跑两遍（仪器，不是候选）=====\n"
    "            //   每一遍都把三路游标 / 掩码字游标 / 计数从头初始化，写进去的槽位与字节与单遍\n"
    "            //   **完全相同**（同一 s 下标、同一值 ⇒ 幂等）⇒ 输出不变，只多花一遍归并的时间。\n"
    "            //   ⇒ Δ(c4) 就是「归并段」在 c4 里的份额：若 Δ≈0，说明 c4 根本没进 F2 臂。\n"
    "            for (int64_t rep = 0; rep < 2; ++rep) {\n"
    "            int64_t wb0 = 0, bt0 = 0, wb1 = 0, bt1 = 0, wb2 = 0, bt2 = 0;\n"
)
assert s.count(old_open) == 1, s.count(old_open)
s = s.replace(old_open, new_open)

# ---- 关掉 rep 循环（在 F2_COUNT 计数探针块之后、每查询的尾屏障之前）----
old_close = (
    "                tr.SetValue((uint32_t)(4 * q + 3), (int32_t)ns);\n"
    "            }\n"
    "#endif\n"
    "            PipeBarrier<PIPE_ALL>();\n"
)
new_close = (
    "                tr.SetValue((uint32_t)(4 * q + 3), (int32_t)ns);\n"
    "            }\n"
    "#endif\n"
    "            }   // [v518] rep 循环结束：第二遍把同一批槽再写一遍（逐字节幂等）\n"
    "            PipeBarrier<PIPE_ALL>();\n"
)
assert s.count(old_close) == 1, s.count(old_close)
s = s.replace(old_close, new_close)

assert s != orig
io.open(k, "w", encoding="utf-8", newline="").write(s)
print("kernel patched:", k, "bytes", len(s.encode("utf-8")))
import hashlib
print("md5", hashlib.md5(s.encode("utf-8")).hexdigest().upper())
