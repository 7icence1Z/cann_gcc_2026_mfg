# -*- coding: utf-8 -*-
"""Gate 5 —— v2069-t10-combo 的「零 T9 回归」机械核对。

四条断言（任一失败即非 0 退出）：

  A. `RadiusUbDirect` 在 v2069 与 `v2058-t8-halo2d-ycast` 里**逐字节相同**
     （花括号配平取整函数体，含签名行；比较时先把注释行去掉，因为 v2069 是去注释版）
  B. `RadiusUbDirect` 体内 `Sort32` = 0、`RadiusSortBatch` = 0
     ⇒ c6 走的是 T8 那一版，没有 `v2061` 的 Sort32 机身回归
  C. `op_host/radius.cpp` md5 == `7183ffb1ed…`（= v2058，`cap = 20`，无 `v2064` 的 `cap=8`）
     且 `op_kernel/radius_tiling.h` / `tiling_key_radius.h` 也与 v2058 逐字节相同
  D. 四条 `A1/A2/A3/A4` 之外的结构账：4 文件 < 399,360 B、CRLF = 0、
     `RadiusGlobalCSR` 区段内不出现 `RadiusSortBatch` / `RadiusMrg4`

用法：python -X utf8 -B build/v2069_t10_gate/verify_t8_clean.py
"""
import hashlib
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

NEW = "v2069-t10-combo"
OLD = "v2058-t8-halo2d-ycast"
FILES = ["op_host/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_kernel/radius.cpp"]
EXPECT = {
    "op_host/radius.cpp": "7183ffb1ed",
    "op_kernel/radius_tiling.h": "1036a15004",
    "op_kernel/tiling_key_radius.h": "afada4ae46",
}
LIMIT = 399360

g_bad = 0


def bad(msg):
    global g_bad
    g_bad += 1
    print("  FAIL  " + msg)


def ok(msg):
    print("  ok    " + msg)


def rd(p):
    return io.open(p, encoding="utf-8", newline="").read()


def strip_comments(text):
    """与 build/v2065_t9_gate/strip_comments.py 同口径（只丢整行 // 注释）。"""
    out = []
    for ln in text.split("\n"):
        s = ln.lstrip()
        if s.startswith("//"):
            continue
        out.append(ln)
    return "\n".join(out)


def func_span(text, anchor):
    i = text.index(anchor)
    k = text.index("{", i)
    depth = 0
    while k < len(text):
        c = text[k]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i, k + 1
        k += 1
    raise AssertionError("unbalanced braces for " + anchor)


def main():
    pn = os.path.join(ROOT, "ops", "radius", NEW)
    po = os.path.join(ROOT, "ops", "radius", OLD)

    # ---------------- D: 体积 / CRLF -------------------------------------------
    tot = 0
    for rel in FILES:
        b = open(os.path.join(pn, rel), "rb").read()
        tot += len(b)
        md5 = hashlib.md5(b).hexdigest()
        if b.count(b"\r\n"):
            bad("%s CRLF %d 处" % (rel, b.count(b"\r\n")))
        if rel in EXPECT:
            if md5[:10] != EXPECT[rel]:
                bad("%s md5 %s ≠ %s" % (rel, md5[:10], EXPECT[rel]))
            else:
                ok("%-34s md5 %s（= v2058）" % (rel, md5[:10]))
        else:
            ok("%-34s md5 %s  %d B" % (rel, md5[:10], len(b)))
    if tot >= LIMIT:
        bad("4-file %d B ≥ %d B" % (tot, LIMIT))
    else:
        ok("4-file 合计 %d B < %d B（余量 %d B）" % (tot, LIMIT, LIMIT - tot))

    # ---------------- A/B: RadiusUbDirect --------------------------------------
    kn = rd(os.path.join(pn, "op_kernel", "radius.cpp"))
    ko = rd(os.path.join(po, "op_kernel", "radius.cpp"))
    anc = "__aicore__ inline bool RadiusUbDirect"
    n0, n1 = func_span(kn, anc)
    o0, o1 = func_span(ko, anc)
    bn, bo = kn[n0:n1], ko[o0:o1]
    ok("RadiusUbDirect  v2069 = %d 行 / %d B ; v2058 = %d 行 / %d B"
       % (bn.count("\n") + 1, len(bn.encode()), bo.count("\n") + 1, len(bo.encode())))
    if strip_comments(bn) != strip_comments(bo):
        bad("RadiusUbDirect 与 v2058 不逐字节相同")
    else:
        ok("RadiusUbDirect 与 v2058 逐字节相同（去注释口径）")
    for tok in ("Sort32", "RadiusSortBatch", "RadiusSort512", "RadiusMrg4"):
        if tok in bn:
            bad("RadiusUbDirect 体内出现 `%s`" % tok)
    ok("RadiusUbDirect 体内 Sort32 / RadiusSortBatch / RadiusSort512 / RadiusMrg4 各 0 次")

    # ---------------- D: CSR 区段不含 v2061 排序族 ------------------------------
    i = kn.index("// ============ [v2023]")
    j = kn.index("// ======== [CORE-END] ========")
    csr = kn[i:j]
    ok("CSR 区段 %d 行 / %d B" % (csr.count("\n") + 1, len(csr.encode())))
    for tok in ("RadiusSortBatch", "RadiusMrg4"):
        if tok in csr:
            bad("CSR 区段出现 `%s`" % tok)
    ok("CSR 区段内 RadiusSortBatch / RadiusMrg4 各 0 次")

    # ---------------- 三条补丁的符号都在 --------------------------------------
    for tok in ("RadiusTile4Scan", "RadiusSmallDirect", "RadiusGlobalCSR",
                "RadiusCsrPrefixVec", "RadiusCsrGatherTab", "RadiusCsrCidPlanesF"):
        n = kn.count(tok)
        if n == 0:
            bad("缺符号 " + tok)
        else:
            ok("%-22s 出现 %d 次" % (tok, n))

    print()
    if g_bad:
        print("RESULT: FAIL  （%d 条不满足）" % g_bad)
        return 1
    print("RESULT: PASS  （%s 零 T9 回归：UbDirect 逐字节同 T8 / host md5 同 T8 / "
          "4-file < 399360 B / CRLF 0）" % NEW)
    return 0


if __name__ == "__main__":
    sys.exit(main())
