# -*- coding: utf-8 -*-
"""v2361-us4-nofma: 把 v2335 的 FMA hunk 反演回 v2323 的 `Mul + Add` 形态。

规则（唯一变量）：
  v2335 lines 2625..2645  (21 行：FMA 注释块 9 行 + FMA 代码 12 行)
    -> v2323 lines 2612..2627 (16 行：Mul + Add 代码)

读/写一律 io.open(..., newline='')，不做任何换行翻译；写盘编码 utf-8 无 BOM。
"""
import hashlib
import io
import sys

BASE = "ops/radius/v2335-us4-fma/op_kernel/radius.cpp"
ANC = "ops/radius/v2323-v2202-best/op_kernel/radius.cpp"
DST = "ops/radius/v2361-us4-nofma/op_kernel/radius.cpp"

# 1-based, 闭区间
BEFORE_LO, BEFORE_HI = 2625, 2645   # v2335
AFTER_LO, AFTER_HI = 2612, 2627     # v2323


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


def md5_file(p):
    with open(p, "rb") as f:
        return hashlib.md5(f.read()).hexdigest()


base = load(BASE)
anc = load(ANC)
dst = load(DST)

# 守卫：dst 此刻必须与 base 逐行相同（证明这是在纯净副本上改）
if dst != base:
    sys.exit("FATAL: 副本与 v2335 不逐行相同，拒绝改")

removed = base[BEFORE_LO - 1:BEFORE_HI]
inserted = anc[AFTER_LO - 1:AFTER_HI]

print("removed %d lines (v2335 L%d-%d):" % (len(removed), BEFORE_LO, BEFORE_HI))
for k, ln in enumerate(removed):
    print("  - %5d | %s" % (BEFORE_LO + k, ln))
print("inserted %d lines (v2323 L%d-%d):" % (len(inserted), AFTER_LO, AFTER_HI))
for k, ln in enumerate(inserted):
    print("  + %5d | %s" % (AFTER_LO + k, ln))

# 断言：inserted 里不许残留 MulAddDst，removed 里必须有
if any("MulAddDst" in ln for ln in inserted):
    sys.exit("FATAL: 反演目标里仍有 MulAddDst")
if not any("MulAddDst" in ln for ln in removed):
    sys.exit("FATAL: 被删块里没有 MulAddDst")

out = base[:BEFORE_LO - 1] + inserted + base[BEFORE_HI:]
text = "\n".join(out)
with io.open(DST, "w", encoding="utf-8", newline="") as f:
    f.write(text)

print("\nwrote %s" % DST)
print("lines %d -> %d (delta %+d)" % (len(base) - 1, len(out) - 1, len(out) - len(base)))
print("md5 before=%s after=%s" % (md5_file(BASE), md5_file(DST)))
