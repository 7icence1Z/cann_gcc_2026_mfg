# -*- coding: utf-8 -*-
"""v2363-uspipe-nofma = v2360-uspipe 整目录复制，只把 FMA hunk 反演回 v2323 的 `Mul + Add`。

hunk 定位策略：不信行号，用 v2335 的 FMA 原文块（21 行）在 v2360 里**逐字搜索**，
搜到唯一一处才改；再断言它与 v2360 自己的 `GatherMask` 块（周期 3 掩码）不重叠。
读/写一律 io.open(..., newline='')，写盘 utf-8 无 BOM、不翻译换行。
"""
import hashlib
import io
import sys

PARENT = "ops/radius/v2360-uspipe/op_kernel/radius.cpp"
FMA_SRC = "ops/radius/v2335-us4-fma/op_kernel/radius.cpp"   # 改前原文的出处
ANC = "ops/radius/v2323-v2202-best/op_kernel/radius.cpp"    # 改后原文的出处
DST = "ops/radius/v2363-uspipe-nofma/op_kernel/radius.cpp"

FMA_LO, FMA_HI = 2625, 2645          # v2335 里的 FMA 块（1-based 闭区间）
AFTER_LO, AFTER_HI = 2612, 2627      # v2323 里的 Mul+Add 块
EXPECT_PARENT_MD5 = "d836862099e3d3944bf48ef1c1c81e00"
EXPECT_PARENT_BYTES = 342922


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


def raw(p):
    with open(p, "rb") as f:
        return f.read()


parent = load(PARENT)
fmasrc = load(FMA_SRC)
anc = load(ANC)
dst = load(DST)

# --- 守卫 1：父包 md5 / 字节数 ---
h = hashlib.md5(raw(PARENT)).hexdigest()
nb = len(raw(PARENT))
if h != EXPECT_PARENT_MD5 or nb != EXPECT_PARENT_BYTES:
    sys.exit("FATAL: v2360 kernel md5/字节数对不上: %s / %d（期望 %s / %d）"
             % (h, nb, EXPECT_PARENT_MD5, EXPECT_PARENT_BYTES))
print("[OK] 父包 v2360 kernel md5=%s bytes=%d" % (h, nb))

# --- 守卫 2：副本此刻必须与父包逐行相同 ---
if dst != parent:
    sys.exit("FATAL: 副本与 v2360 不逐行相同，拒绝改")

# --- 定位：v2335 的 FMA 块在 v2360 里的唯一位置（逐字搜索）---
block = fmasrc[FMA_LO - 1:FMA_HI]
n = len(block)
hits = [i for i in range(len(parent) - n + 1) if parent[i:i + n] == block]
if len(hits) != 1:
    sys.exit("FATAL: FMA 原文块在 v2360 里命中 %d 处（应为 1）: %s"
             % (len(hits), [k + 1 for k in hits]))
lo = hits[0] + 1
hi = lo + n - 1
print("[OK] FMA hunk 在 v2360 的实际位置 = L%d..L%d（v2335 L%d..L%d + %d）"
      % (lo, hi, FMA_LO, FMA_HI, lo - FMA_LO))

# --- 守卫 3：与 v2360 的 GatherMask 块不重叠 ---
gm_lo = next(i + 1 for i, ln in enumerate(parent) if "nd3 = nvu * (uint32_t)DD" in ln)
gm_hi = next(i + 1 for i, ln in enumerate(parent)
             if "m3[384].template ReinterpretCast<uint32_t>()" in ln)
print("[OK] v2360 GatherMask hunk = L%d..L%d" % (gm_lo, gm_hi))
if not (hi < gm_lo or lo > gm_hi):
    sys.exit("FATAL: 两个 hunk 重叠（FMA L%d-%d / GatherMask L%d-%d）" % (lo, hi, gm_lo, gm_hi))
print("[OK] 两 hunk 不重叠（FMA L%d-%d 在 GatherMask L%d-%d 之后 %d 行）"
      % (lo, hi, gm_lo, gm_hi, lo - gm_hi))

removed = parent[lo - 1:hi]
inserted = anc[AFTER_LO - 1:AFTER_HI]
print("\n--- 改前（FMA 形态，v2360 原文 L%d-%d，逐字取自 v2335 L%d-%d）---"
      % (lo, hi, FMA_LO, FMA_HI))
for k, ln in enumerate(removed):
    print("  - %5d | %s" % (lo + k, ln))
print("--- 改后（Mul+Add 形态，v2363 L%d-%d，逐字取自 v2323 L%d-%d）---"
      % (lo, lo + len(inserted) - 1, AFTER_LO, AFTER_HI))
for k, ln in enumerate(inserted):
    print("  + %5d | %s" % (lo + k, ln))

if any("MulAddDst" in ln for ln in inserted):
    sys.exit("FATAL: 反演目标里仍有 MulAddDst")
n_call = sum(1 for ln in removed if ln.lstrip().startswith("MulAddDst("))
n_any = sum("MulAddDst" in ln for ln in removed)
if n_call != 2 or n_any < n_call:      # 恰好 2 处调用；注释里另有多处提及，不数
    sys.exit("FATAL: 被删块里 MulAddDst 调用 %d 处（应 2）、提到 %d 行" % (n_call, n_any))

out = parent[:lo - 1] + inserted + parent[hi:]
with io.open(DST, "w", encoding="utf-8", newline="") as f:
    f.write("\n".join(out))

print("\n[WRITE] %s" % DST)
print("  lines %d -> %d (delta %+d)" % (len(parent) - 1, len(out) - 1, len(out) - len(parent)))
print("  bytes %d -> %d" % (nb, len(raw(DST))))
print("  md5   %s -> %s" % (h, hashlib.md5(raw(DST)).hexdigest()))
