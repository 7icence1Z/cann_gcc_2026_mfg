# -*- coding: utf-8 -*-
"""[v2066] ② 让 kW 档（k%8!=0）真的能进 CSR，并保住 `RadiusUbDirect` 兜底。

改两处（都是纯增量、k%8==0 路径一字不动）：
  P1 `Process()`：`(kk & 7) == 0` 那道「快路」判据之外，给 `k%8 != 0` 开一次 CSR 尝试
     （`RadiusGlobalCSR<2,false>` 自己 fail-closed ⇒ 失败后快/慢路选择与父包逐字相同）。
  P2 `RadiusRunRange()`：UbDirect 的 `if constexpr` 从 `!USE_CSR` 松成
     `!USE_CSR || (DD == 2 && !FP16)` ⇒ 只有「D=2/fp32/USE_CSR=1」这一个实例带回 c6 的兜底臂
     （c3/c4/c5 的实例一个字节不变），CSR 退了就回 219.7 µs 的旧臂，不落到没在 c6 上验过的 GridScan。
"""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KER = ROOT / "ops" / "radius" / "v2066-c6-2dgrid" / "op_kernel" / "radius.cpp"

s = io.open(KER, "r", encoding="utf-8", newline="").read()
assert "\r" not in s
n0 = len(s.encode("utf-8"))

PAIRS = []

# ---------- P1: Process() 里给 kW 开一次 CSR 尝试 ----------
PAIRS.append((
    """    if (off == 0 && (kk & 7) == 0) {
        if constexpr (!SMALL_US && USE_CSR) {
""",
    """    // [v2066] kW 档（k%8 != 0，c6）：上面那条「行首 64 B 对齐」判据不覆盖它（慢路），
    //   但 CSR 臂自己的 `kW` 门 + staging 预算闸是 fail-closed 的 ⇒ 先试一次。
    //   返回 false 时下面的快/慢路选择与父包**逐字相同**（`k%8!=0` 仍走慢路 + 写守卫）。
    if (off == 0 && (kk & 7) != 0) {
        if constexpr (!SMALL_US && USE_CSR) {
            if (td_.d == 2u && td_.isFp16 == 0u) {
                if (RadiusGlobalCSR<2, false>(args_, DevSyncAll{})) { return; }
            }
        }
    }
    if (off == 0 && (kk & 7) == 0) {
        if constexpr (!SMALL_US && USE_CSR) {
""",
))

# ---------- P2: USE_CSR=1 的 D=2/fp32 实例带回 UbDirect 兜底 ----------
PAIRS.append((
    """    if constexpr (!SMALL_US && !USE_CSR) {
        // [v2045 · 唯一变量①] v2036 的 c6 UB-CSR 窄带臂**整块删除**：""",
    """    // [v2066] `USE_CSR=1` 里唯一保留 UbDirect 的实例 = D=2/fp32（就是 c6 那一支）：
    //   CSR 的 kW 档要 fail-closed，退回 219.7 µs 的旧臂比落到「没在 c6 上验过」的 GridScan 安全；
    //   c3(f16)/c4/c5 的三个实例仍整块裁掉，inline 预算不动。
    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {
        // [v2045 · 唯一变量①] v2036 的 c6 UB-CSR 窄带臂**整块删除**：""",
))

for old, new in PAIRS:
    if s.count(old) != 1:
        sys.exit("FAIL count=%d for %.50r" % (s.count(old), old))
    s = s.replace(old, new, 1)

KER.write_text(s, encoding="utf-8", newline="\n")
b = KER.read_bytes()
print("kernel %d -> %d (%+d) CR=%d" % (n0, len(b), len(b) - n0, b.count(b"\r")))
