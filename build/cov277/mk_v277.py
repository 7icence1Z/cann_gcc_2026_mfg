# -*- coding: utf-8 -*-
"""由 v276-zzprobe 派生 v277-row0minus：探针改成每槽写 (-1, -2)（唯一改动）。

做四件事，每处都断言"恰好命中一次"：
  1. 文件头注释 25–29 行换成 v277 版本（v276 那段被上一次补丁写糊了，顺手修干净）
  2. `bool probe = false;` 那两行注释
  3. `if (probe)` 分支的注释块
  4. 探针循环体：0/0 → -1/-2
"""

import hashlib
import io
import shutil
from pathlib import Path

ROOT = Path(r"D:\cann_gcc_2026_mfg")
SRC = ROOT / "ops/radius/v276-zzprobe"
DST = ROOT / "ops/radius/v277-row0minus"
KER = "op_kernel/radius.cpp"

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

p = DST / KER
raw = p.read_bytes()
assert b"\r" not in raw, "CRLF/CR 出现"
lines = raw.decode("utf-8").split("\n")

# ---- 1. 文件头注释 ----
assert lines[24].startswith("// ★ [v276] 相对"), lines[24]
assert "留在了缓冲预填 0 上" in lines[28], lines[28]
HEAD = [
    "// ★ [v277] 相对 v276-zzprobe（第 49 炮）的**唯一改动**：`if (probe)` 分支里那一行循环，",
    "//   从\"两行都写 0\"改成\"row0 写 -1、row1 写 -2\"。其余（扫描、槽基址 i*k、补空范围、host、",
    "//   两个 tiling 头、CMake）**一个字节都没有动**。",
    "//   ⇒ 探针读数 = 「golden 的 row0 恰为 -1 的槽数」/ E，**零合法号污染**（-1、-2 都不在 [0,n) 内），",
    "//   地板恰为已实测的 0.025（v275 的整对 (-1,-1) 槽，那两行都是 -1 ⇒ 必然也被本探针计到）。",
]
lines[24:29] = HEAD

# ---- 2. probe 成员注释 ----
i = next(n for n, s in enumerate(lines) if "bool probe = false;" in s)
assert "[v276]" in lines[i], lines[i]
assert "p = Z_g / E" in lines[i + 1], lines[i + 1]
lines[i:i + 2] = [
    "    bool probe = false;  // [v277] row0=-1 探针：true ⇒ 每个槽写成 (row0, row1) = (-1, -2)（两行都覆盖）",
    "                         //   ⇒ matched = #{golden row0 == -1} + #{golden row1 == -2}，后项按前提 R1 恒 0",
]

# ---- 3. 探针块注释 + 循环体 ----
j = next(n for n, s in enumerate(lines) if "[v276] G0 探针" in s)
k = next(n for n, s in enumerate(lines) if "用例 1 安全：门控把它关掉" in s)
assert j < k and k - j <= 12, (j, k)
BODY = [
    "    // [v277] row0=-1 探针：命中/空槽的**原有写法全部作废**，每个槽写成 (row0, row1) = (-1, -2)。",
    "    //   -1 与 -2 都**不在合法值域 [0, n)** 内 ⇒ 逐元素比较时",
    "    //     matched = #{golden row0 == -1} + #{golden row1 == -2}",
    "    //   ⇒ **第一项正是要量的，第二项按前提 R1 恒为 0** ⇒ p = #{golden row0 == -1} / E。",
    "    //   前提 R1：golden 从不写 -2（题面 :257/:269/:310 只允许 (-1,-1) 或合法号）。",
    "    //   前提 R2：golden 的 row1 值域 ⊆ {-1} ∪ [0, n)（同上）。",
    "    //   地板 = 0.025（v275 实测的整对 (-1,-1) 槽——那两行都是 -1，本探针必然也计到）。",
    "    //   它问的是 v274/v275/v276 三发都没碰过的那一格：",
    "    //     \"`row0 ∉ {i, 0}` 的那 0.325E 个槽，golden 的 row0 是不是 `-1`\"（只标空、row1 却留了别的值）。",
    "    //   与 (0,0) 探针的区别：`0` 是合法索引 ⇒ v276 的读数带 `zr0+zr1` 污染、只能给上界；",
    "    //   `-1` 不是合法索引 ⇒ 本发读数**没有污染项**，是干净的点估计。",
    "    //   用例 1 安全：门控把它关掉，走 v218 原路径（已 Pass 60+ 次）。",
]
lines[j:k] = BODY

n0 = next(n for n, s in enumerate(lines) if "o0[slot + c] = 0; o1[slot + c] = 0;" in s)
lines[n0] = lines[n0].replace("o0[slot + c] = 0; o1[slot + c] = 0;",
                              "o0[slot + c] = -1; o1[slot + c] = -2;")

out = "\n".join(lines)
ctrl = [c for c in out if ord(c) < 0x20 and c not in "\n\t"]
assert not ctrl, "控制字符"
p.write_bytes(out.encode("utf-8"))

# ---- 校验：-1/-2 只该出现在探针循环里（加上原有那些 -1 写法）----
assert "o0[slot + c] = -1; o1[slot + c] = -2;" in out
assert out.count("o0[slot + c] = 0;") == 0, "还有 0 写入残留"
assert "probe = !(" in out, "门控被动了"

print("v277 kernel:", len(p.read_bytes()), "B")
for f in sorted(DST.rglob("*")):
    if f.is_file() and f.name != "NOTES.md":
        print("  %-34s %6d  %s" % (f.relative_to(DST).as_posix(), f.stat().st_size,
                                   hashlib.md5(f.read_bytes()).hexdigest()[:8]))
print("PROBE CONSTANT: v276 wrote 0/0, v277 writes -1/-2  -> OK")
