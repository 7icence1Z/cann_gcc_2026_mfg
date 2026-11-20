import io, sys

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

p = "build/overnight/PRE_REG_1118.md"
s = open(p, encoding="utf-8", newline="").read()

# F7 / P3 arithmetic: 1.0 - 0.50625 = 0.49375 -> 0.4938
s = s.replace("差 `0.4926`", "差 `0.4938`", 1)
s = s.replace("| `0.4926` |", "| `0.4938` |", 1)

# I2 restated so it does not overclaim the 160 grid
old_i2 = "| **I2** | `p ∈ (1/160)·ℤ` | 网格事实本身（`Z = E/160`），不是发现 |"
new_i2 = ("| **I2** | `p` 必落在 `1/(2E₂)` 网格上；既有 30 条读数的分母最小值为 `160` | "
          "网格事实本身（`D = 2E` + `Z = E/160`），不是发现；**只允许说\"分母不是 80\"，不许说 `E₂ = 160`** |")
assert old_i2 in s
s = s.replace(old_i2, new_i2, 1)

# 6.3 note: both encodings use bx as the low digit; only the radix differs
old_note = ("> ⚠️ #3 与 #1 的编码**互为镜像**：`#1` 用 `bx` 当低位（`base=64`）、`#3` 用 `bx` 当低位（`base=16/32`）。"
            "低位宽度不同 ⇒ **#3 的 `bx ≤ 15` 上限比 #1 紧**（`#1` 的 `bx ≤ 63`）。")
new_note = ("> ⚠️ #1 与 #3 都把 `bx` 放在低位，区别只在**进制**：`#1` 用 `base = 64`（`bx ≤ 63`），"
            "`#3` 用 `base = 16`（`E₂=160`，`bx ≤ 15`）或 `32`（`E₂=320`，`bx ≤ 31`）。"
            "⇒ **#3 的 `bx` 上限比 #1 紧，读 `bx` 时不许混用两套进制**。")
assert old_note in s
s = s.replace(old_note, new_note, 1)

open(p, "w", encoding="utf-8", newline="\n").write(s)
b = s.encode()
print("bytes", len(b), "CRLF", b.count(b"\r\n"), "lines", s.count("\n"))
