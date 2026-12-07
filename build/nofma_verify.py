# -*- coding: utf-8 -*-
"""v2361-us4-nofma 自检：hunk 内 == v2323 / hunk 外 == v2335 + 编码体检 + 伴生文件 md5。"""
import hashlib
import io
import os
import sys

P_BASE = "ops/radius/v2335-us4-fma/op_kernel/radius.cpp"
P_ANC = "ops/radius/v2323-v2202-best/op_kernel/radius.cpp"
P_DST = "ops/radius/v2361-us4-nofma/op_kernel/radius.cpp"

BEFORE_LO, BEFORE_HI = 2625, 2645   # v2335 的 FMA hunk（改前）
AFTER_LO, AFTER_HI = 2612, 2627     # v2323 的 Mul+Add hunk（改后）
EXPECT_LINES = BEFORE_HI - BEFORE_LO + 1 - (AFTER_HI - AFTER_LO + 1)  # 净删行数


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


def raw(p):
    with open(p, "rb") as f:
        return f.read()


base, anc, dst = load(P_BASE), load(P_ANC), load(P_DST)
a_base, a_anc, a_dst = raw(P_BASE), raw(P_ANC), raw(P_DST)

ok = True


def check(name, cond, detail=""):
    global ok
    print("[%s] %s%s" % ("PASS" if cond else "FAIL", name, ("  " + detail) if detail else ""))
    if not cond:
        ok = False


# --- 断言 1：hunk 内与 v2323 逐行相同 -----------------------------------------
hunk_dst = dst[BEFORE_LO - 1:BEFORE_LO - 1 + (AFTER_HI - AFTER_LO + 1)]
hunk_anc = anc[AFTER_LO - 1:AFTER_HI]
check("ASSERT-1  hunk 内 == v2323（逐行）", hunk_dst == hunk_anc,
      "v2361 L%d-%d  vs  v2323 L%d-%d" % (BEFORE_LO, BEFORE_LO + len(hunk_dst) - 1, AFTER_LO, AFTER_HI))

# --- 断言 2：hunk 外与 v2335 逐行相同 -----------------------------------------
head_dst, head_base = dst[:BEFORE_LO - 1], base[:BEFORE_LO - 1]
tail_dst = dst[BEFORE_LO - 1 + len(hunk_dst):]
tail_base = base[BEFORE_HI:]
check("ASSERT-2a hunk 外（头）== v2335（逐行）", head_dst == head_base, "L1-%d" % (BEFORE_LO - 1))
check("ASSERT-2b hunk 外（尾）== v2335（逐行）", tail_dst == tail_base,
      "v2361 L%d-  vs  v2335 L%d-" % (BEFORE_LO + len(hunk_dst), BEFORE_HI + 1))
check("ASSERT-2  净删 %d 行（%d -> %d）" % (EXPECT_LINES, len(base) - 1, len(dst) - 1),
      len(base) - len(dst) == EXPECT_LINES)

# --- 断言 3：hunk 外整文件可复原 ---------------------------------------------
rebuilt = base[:BEFORE_LO - 1] + hunk_dst + base[BEFORE_HI:]
check("ASSERT-3  v2335 只替换该 hunk 即得 v2361（整文件逐行）", rebuilt == dst)

# --- 断言 4：FMA 已彻底消失、MulAddDst 只剩门禁 shim --------------------------
fma_lines = [i + 1 for i, ln in enumerate(dst) if "MulAddDst" in ln]
# 门禁 shim 在 v2335 L1247-1258（注释 1 行 + 声明 1 行提到该名字）；hunk 外不许再有
shim_only = all(1247 <= k <= 1258 for k in fma_lines)
check("ASSERT-4  kernel 里 MulAddDst 仅剩门禁 shim（L1247-1258）", shim_only and len(fma_lines) == 2,
      "行号 %s" % fma_lines)
check("ASSERT-4b hunk 内无 MulAddDst", not any("MulAddDst" in ln for ln in hunk_dst))

# --- 断言 5：门禁 shim 仍在（FPGATE_LAND） ------------------------------------
n_gate = sum(1 for ln in dst if "FPGATE_LAND" in ln)
check("ASSERT-5  门禁 shim 保留（FPGATE_LAND >= 2 处）", n_gate >= 2, "%d 处" % n_gate)

# --- 编码体检 ------------------------------------------------------------------
for tag, b, p in (("v2361", a_dst, P_DST),):
    crlf = b.count(b"\r\n")
    bom = b.startswith(b"\xef\xbb\xbf")
    text = b.decode("utf-8")
    ctrl = [(i, repr(c)) for i, c in enumerate(text) if ord(c) < 0x20 and c not in "\n\t"]
    fffd = text.count("\ufffd")
    print("\n--- 编码体检 %s ---" % p)
    print("  bytes=%d  md5=%s" % (len(b), hashlib.md5(b).hexdigest()))
    print("  CRLF=%d  BOM=%s  U+FFFD=%d  ctrl(!=\\n,\\t)=%d" % (crlf, bom, fffd, len(ctrl)))
    check("CRLF == 0", crlf == 0, str(crlf))
    check("BOM 无", not bom)
    check("U+FFFD == 0", fffd == 0)
    check("控制字符 == 0", len(ctrl) == 0, str(ctrl[:5]))

# --- 伴生文件 md5（必须与 v2335 逐字节相同）----------------------------------
EXPECT = {
    "op_host/radius.cpp": "3a9117f4cbec71b55c9dc38203abcd38",
    "op_kernel/radius_tiling.h": "1036a15004028cf2b3069319c56a7618",
    "op_kernel/tiling_key_radius.h": "afada4ae46bf3485043760dd0bd40bde",
}
print("\n--- 伴生文件 md5 ---")
for rel, want in EXPECT.items():
    p_dst = os.path.join("ops/radius/v2361-us4-nofma", rel)
    p_par = os.path.join("ops/radius/v2335-us4-fma", rel)
    h_dst = hashlib.md5(raw(p_dst)).hexdigest()
    h_par = hashlib.md5(raw(p_par)).hexdigest()
    same = raw(p_dst) == raw(p_par)
    check("%s md5 == %s" % (rel, want), h_dst == want and same, "got=%s parent=%s" % (h_dst, h_par))

# --- 体积 ----------------------------------------------------------------------
total = 0
for rel in ["op_host/radius.cpp", "op_kernel/radius.cpp",
            "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
    total += len(raw(os.path.join("ops/radius/v2361-us4-nofma", rel)))
print("\n4 文件总字节 = %d  (限 390000)" % total)
check("4 文件总字节 < 390000", total < 390000, str(total))

print("\nRESULT: %s" % ("ALL PASS" if ok else "FAILED"))
sys.exit(0 if ok else 1)
