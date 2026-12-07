# -*- coding: utf-8 -*-
"""[v2066] 小修：掩码位序跟 `V352_LSB` 走 + 修掉 kW 档下过时的 `kk8` 注释。"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KER = ROOT / "ops" / "radius" / "v2066-c6-2dgrid" / "op_kernel" / "radius.cpp"

s = io.open(KER, "r", encoding="utf-8", newline="").read()
assert "\r" not in s
n0 = len(s.encode("utf-8"))

PAIRS = [
    (
        """    // [v2023] `kk8` = 整行 lane 数（`a.k` 已由入场门保证是 8 的倍数）⇒ 32 B/64 B 对齐天然满足。
""",
        """    // [v2023] `kk8` = 整行 lane 数（k%8==0 时 = k；kW 时 = ceil8(k)）⇒ 32 B/64 B 对齐天然满足。
""",
    ),
    (
        """            if ((p % rst) < (int32_t)kk) { pat[p >> 5] |= (int32_t)(1u << (uint32_t)(p & 31)); }""",
        """            //   位序跟 `V352_LSB`（与 `CompareScalar` 掩码同一开关）：1 = LSB-first，0 = MSB-first
            if ((p % rst) < (int32_t)kk) {
                pat[p >> 5] |= (int32_t)(1u << (uint32_t)(V352_LSB ? (p & 31) : (31 - (p & 31))));
            }""",
    ),
]

for old, new in PAIRS:
    if s.count(old) != 1:
        sys.exit("FAIL count=%d for %.40r" % (s.count(old), old))
    s = s.replace(old, new, 1)

KER.write_text(s, encoding="utf-8", newline="\n")
b = KER.read_bytes()
print("kernel %d -> %d (%+d) CR=%d" % (n0, len(b), len(b) - n0, b.count(b"\r")))
