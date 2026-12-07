# -*- coding: utf-8 -*-
"""v2363-uspipe-nofma 自检：
  ① hunk 内 == v2323（逐行）   ② hunk 外 == v2360（逐行）
  ③ v2360 只替换该 hunk 即得 v2363   ④ v2360 的 GatherMask hunk 原封不动
  ⑤ 两 hunk 不重叠   ⑥ 伴生文件 md5 == v2360 / 期望值   ⑦ 编码体检 + 体积
"""
import hashlib
import io
import os
import sys

P_PAR = "ops/radius/v2360-uspipe/op_kernel/radius.cpp"
P_ANC = "ops/radius/v2323-v2202-best/op_kernel/radius.cpp"
P_DST = "ops/radius/v2363-uspipe-nofma/op_kernel/radius.cpp"

BEFORE_LO, BEFORE_HI = 2664, 2684    # v2360 的实际 hunk 位置
AFTER_LO, AFTER_HI = 2612, 2627      # v2323 的 Mul+Add
EXPECT_DELTA = (AFTER_HI - AFTER_LO + 1) - (BEFORE_HI - BEFORE_LO + 1)
GM_LO, GM_HI = 2585, 2594            # v2360 的 GatherMask hunk（nd3 块）
EXPECT_COMPANION = {
    "op_host/radius.cpp": "3a9117f4cbec71b55c9dc38203abcd38",
    "op_kernel/radius_tiling.h": "1036a15004028cf2b3069319c56a7618",
    "op_kernel/tiling_key_radius.h": "afada4ae46bf3485043760dd0bd40bde",
}


def load(p):
    with io.open(p, "r", encoding="utf-8", newline="") as f:
        return f.read().split("\n")


def raw(p):
    with open(p, "rb") as f:
        return f.read()


par, anc, dst = load(P_PAR), load(P_ANC), load(P_DST)
a_par, a_dst = raw(P_PAR), raw(P_DST)
ok = True


def check(name, cond, detail=""):
    global ok
    print("[%s] %s%s" % ("PASS" if cond else "FAIL", name, ("  " + detail) if detail else ""))
    if not cond:
        ok = False


print("v2360 父包: %d lines / %d B / md5 %s"
      % (len(par) - 1, len(a_par), hashlib.md5(a_par).hexdigest()))
print("v2363 本包: %d lines / %d B / md5 %s"
      % (len(dst) - 1, len(a_dst), hashlib.md5(a_dst).hexdigest()))

# ① hunk 内
nl = AFTER_HI - AFTER_LO + 1
hunk = dst[BEFORE_LO - 1:BEFORE_LO - 1 + nl]
check("ASSERT-1  hunk 内 == v2323（逐行，%d 行）" % nl, hunk == anc[AFTER_LO - 1:AFTER_HI],
      "v2363 L%d-%d vs v2323 L%d-%d" % (BEFORE_LO, BEFORE_LO + nl - 1, AFTER_LO, AFTER_HI))

# ② hunk 外
check("ASSERT-2a hunk 外（头）== v2360（逐行）", dst[:BEFORE_LO - 1] == par[:BEFORE_LO - 1],
      "L1-%d" % (BEFORE_LO - 1))
check("ASSERT-2b hunk 外（尾）== v2360（逐行）", dst[BEFORE_LO - 1 + nl:] == par[BEFORE_HI:],
      "v2363 L%d- vs v2360 L%d-" % (BEFORE_LO + nl, BEFORE_HI + 1))
check("ASSERT-2c 净删 %d 行（%d -> %d）" % (EXPECT_DELTA, len(par) - 1, len(dst) - 1),
      len(dst) - len(par) == EXPECT_DELTA)

# ③ 只替换该 hunk 即得 v2363
check("ASSERT-3  v2360 只替换该 hunk 即得 v2363（整文件逐行）",
      par[:BEFORE_LO - 1] + hunk + par[BEFORE_HI:] == dst)

# ④ GatherMask hunk 原封不动
gm_p = par[GM_LO - 1:GM_HI]
gm_d = dst[GM_LO - 1:GM_HI]
check("ASSERT-4  GatherMask hunk（L%d-%d）逐行未动" % (GM_LO, GM_HI), gm_p == gm_d)
n_gm = sum(1 for ln in gm_d if "GatherMask(c" in ln)
check("ASSERT-4b GatherMask hunk 内 3 处周期 3 调用（c0/c1/c2）", n_gm == 3, "%d 处" % n_gm)
check("ASSERT-4c GatherMask hunk 用 nd3 + m3 三平面（D=3 解交错已换成 GatherMask）",
      any("nd3" in ln for ln in gm_d) and any("m3[384]" in ln for ln in gm_d))

# ⑤ 两 hunk 不重叠
check("ASSERT-5  两 hunk 不重叠（GatherMask L%d-%d / FMA L%d-%d）" % (GM_LO, GM_HI, BEFORE_LO, BEFORE_HI),
      BEFORE_LO > GM_HI, "相距 %d 行" % (BEFORE_LO - GM_HI))

# ⑥ MulAddDst 只剩门禁 shim
fma_lines = [i + 1 for i, ln in enumerate(dst) if "MulAddDst" in ln]
check("ASSERT-6  MulAddDst 仅剩门禁 shim（L1247-1258）",
      all(1247 <= k <= 1258 for k in fma_lines) and len(fma_lines) == 2, "行号 %s" % fma_lines)
check("ASSERT-7  门禁 shim 保留（FPGATE_LAND 出现 >= 2 处）",
      sum(1 for ln in dst if "FPGATE_LAND" in ln) >= 2,
      "%d 处" % sum(1 for ln in dst if "FPGATE_LAND" in ln))

# ⑦ 编码体检
crlf = a_dst.count(b"\r\n")
bom = a_dst.startswith(b"\xef\xbb\xbf")
txt = a_dst.decode("utf-8")
ctrl = [(i, repr(c)) for i, c in enumerate(txt) if ord(c) < 0x20 and c not in "\n\t"]
fffd = txt.count("\ufffd")
print("\n--- 编码体检 %s ---" % P_DST)
print("  CRLF=%d  BOM=%s  U+FFFD=%d  ctrl(!=\\n,\\t)=%d" % (crlf, bom, fffd, len(ctrl)))
check("CRLF == 0", crlf == 0, str(crlf))
check("BOM 无", not bom)
check("U+FFFD == 0", fffd == 0)
check("控制字符 == 0", len(ctrl) == 0, str(ctrl[:5]))

# ⑧ 伴生文件
print("\n--- 伴生文件 md5 ---")
for rel, want in EXPECT_COMPANION.items():
    pd = os.path.join("ops/radius/v2363-uspipe-nofma", rel)
    pp = os.path.join("ops/radius/v2360-uspipe", rel)
    hd, hp = hashlib.md5(raw(pd)).hexdigest(), hashlib.md5(raw(pp)).hexdigest()
    check("%s == %s" % (rel, want), hd == want and raw(pd) == raw(pp), "v2363=%s v2360=%s" % (hd, hp))

# ⑨ 体积
total = sum(len(raw(os.path.join("ops/radius/v2363-uspipe-nofma", rel)))
            for rel in ["op_host/radius.cpp", "op_kernel/radius.cpp",
                        "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"])
print("\n4 文件总字节 = %d  (限 390000)" % total)
check("4 文件总字节 < 390000", total < 390000, str(total))

print("\nRESULT: %s" % ("ALL PASS" if ok else "FAILED"))
sys.exit(0 if ok else 1)
