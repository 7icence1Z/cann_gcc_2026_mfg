#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v2596-us4fast 体积瘦身：按 lead 口径（四文件合计 < 386 000 B）删**整行注释 run**。

沿用 `build/c5_arch/trim_comments.py` 的既定策略（该脚本的 BUDGET=386000 就是这条口径的来源）：
  * 候选 = 连续 >= 2 行的整行注释 run，不含保护字样；
  * 优先级 = **最老的 [vNNNN] 优先删**（越老越可能已被后续包覆盖），同年龄先删字节多的；
  * 只删整行注释，**非注释行必须逐字节不变**（脚本自带断言）；
  * 被删文本**全文归档**到 `build/us4fast/RADIUS_COMMENTS_ARCHIVE.md`（连同行号），信息不丢。

用法：python -B build/us4fast/trim_comments.py <目标字节上限>
"""
import io
import os
import re
import sys

ROOT = r"D:\cann_gcc_2026_mfg"
PKG = os.path.join(ROOT, "ops", "radius", "v2596-us4fast")
FILES = [os.path.join("op_kernel", "radius.cpp"), os.path.join("op_kernel", "radius_tiling.h"),
         os.path.join("op_kernel", "tiling_key_radius.h"), os.path.join("op_host", "radius.cpp")]
KER = os.path.join(PKG, "op_kernel", "radius.cpp")
ARC = os.path.join(ROOT, "build", "us4fast", "RADIUS_COMMENTS_ARCHIVE.md")

TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 385000

# 保护字样：含这些的行所在 run 一律不删（预登记/反证条件、结构锚、静态断言、探针契约）
PROT = ("CORE-BEGIN", "CORE-END", "INJ-ANCHOR", "预登记", "反证条件", "static_assert",
        "RADIUS_PROBE", "[v2596", "v2596")


def is_full_comment(l):
    return l.lstrip().startswith("//")


def ver_of(l):
    m = re.search(r"\[v(\d{4})", l)
    return int(m.group(1)) if m else 0


src = io.open(KER, encoding="utf-8", newline="").read()
assert "\r" not in src
L = src.split("\n")
others_before = [l for l in L if not is_full_comment(l)]

runs, i = [], 0
while i < len(L):
    if is_full_comment(L[i]) and not any(p in L[i] for p in PROT):
        j = i
        while j < len(L) and is_full_comment(L[j]) and not any(p in L[j] for p in PROT):
            j += 1
        if j - i >= 2:
            runs.append((i, j))
        i = j
    else:
        i += 1

cands = []
for (a, b) in runs:
    age = max(ver_of(L[k]) for k in range(a, b))
    nbytes = sum(len((L[k] + "\n").encode("utf-8")) for k in range(a, b))
    cands.append((age, -nbytes, a, b, nbytes))
cands.sort()


def total_bytes():
    return sum(os.path.getsize(os.path.join(PKG, f)) for f in FILES)


cur = total_bytes()
print("起始 4 文件合计 = %d B，目标 < %d B（需删 %d B）" % (cur, TARGET, cur - TARGET))

dead = []          # 被删的 run（行号区间）
deleted = 0
for (age, negb, a, b, nbytes) in cands:
    if cur - deleted <= TARGET:
        break
    dead.append((a, b, age))
    deleted += nbytes

dead.sort()
drop = set()
for (a, b, age) in dead:
    for k in range(a, b):
        drop.add(k)

out = [L[k] for k in range(len(L)) if k not in drop]
new_src = "\n".join(out)
others_after = [l for l in new_src.split("\n") if not is_full_comment(l)]
assert others_after == others_before, "非注释行被改动 —— 立刻中止"

io.open(KER, "w", encoding="utf-8", newline="\n").write(new_src)

# ---- 归档被删文本 ----
with io.open(ARC, "a", encoding="utf-8", newline="\n") as f:
    f.write("\n## 瘦身批次 @ target=%d B\n\n" % TARGET)
    f.write("被删 %d 个 run / %d B（`op_kernel/radius.cpp` 行号为**删除前**的行号）。\n"
            "非注释行逐字节不变（脚本内断言 `others_after == others_before`）。\n\n" % (len(dead), deleted))
    for (a, b, age) in dead:
        f.write("```\n--- L%d-L%d (age v%d) ---\n" % (a + 1, b, age))
        for k in range(a, b):
            f.write(L[k] + "\n")
        f.write("```\n\n")

after = total_bytes()
print("删 %d 个 run / %d B ⇒ 4 文件合计 = %d B（上限 %d，余 %d）"
      % (len(dead), deleted, after, TARGET, TARGET - after))
for f in FILES:
    print("  %-28s %7d B" % (f, os.path.getsize(os.path.join(PKG, f))))
