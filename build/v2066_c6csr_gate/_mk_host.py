# -*- coding: utf-8 -*-
"""[v2066] host 侧 USE_CSR 门放宽（c6: D=2/fp32/单批/k in [9,31]）。"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HOST = ROOT / "ops" / "radius" / "v2066-c6-2dgrid" / "op_host" / "radius.cpp"

s = io.open(HOST, "r", encoding="utf-8", newline="").read()
assert "\r" not in s
n0 = len(s.encode("utf-8"))

OLD = """        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1) && (by <= 1) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= 1024) && (m <= 131072) &&
                                (k >= 32) && (k <= 2048) && ((k & 7) == 0) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
"""

NEW = """        //   [v2066] kW 档（c6）：`D=2 / fp32 / 单批 / SMALL_US==0` 时额外放行 `9 <= k <= 31`（`k&7 != 0`，
        //   `n <= 8192`）。kernel 侧对同形状另有一道 `kW` 门 + staging 预算闸，任一不满足就 `return false`
        //   退回 `RadiusUbDirect`（`USE_CSR==1` 的 D=2/fp32 档仍保留该臂 ⇒ 失败只慢不死）。
        const bool csr_shaped = (SMALL_US == 0u) && (bx <= 1u) && (by <= 1u) &&
                                ((d == 2) || (d == 3)) && (num_cores_aiv == 40) &&
                                (n >= 4096) && (n <= 16777216) &&
                                (m >= 1024) && (m <= 131072) &&
                                (((k >= 32) && (k <= 2048) && ((k & 7) == 0)) ||
                                 ((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&
                                  (k >= 9) && (k <= 31))) &&
                                (r > 0.0f) && (r * r <= 3.402823466e38f);
"""

if s.count(OLD) != 1:
    sys.exit("FAIL: host gate pattern count=%d" % s.count(OLD))
s = s.replace(OLD, NEW, 1)
HOST.write_text(s, encoding="utf-8", newline="\n")
b = HOST.read_bytes()
print("host bytes %d -> %d (+%d) CR=%d" % (n0, len(b), len(b) - n0, b.count(b"\r")))
