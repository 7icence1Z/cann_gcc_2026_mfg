# -*- coding: utf-8 -*-
"""Gate 4 —— `v2071-c6-c3-base` 的「清白性」机械核对（零 v2068 / v2064 回归）。

本包是"拼装基座"，唯一需要防的不是算术错，而是**把负结果的补丁又带回来**。
六组断言，任一失败即非 0 退出：

  A. `RadiusSmallDirect` 与 `v2058-t8-halo2d-ycast` **逐字节相同**（花括号配平取整函数体，
     比较时两边都先丢掉整行 `//`，因为本包是去注释版）
     ⇒ **`v2068-us4-fast` 的 3 段压实（`tmpB` 槽）没有回来**；`GatherMask` 计数必须 = T8 的 23
  B. `RadiusUbDirect` 与 `v2058` 逐字节相同，且体内 `Sort32` / `RadiusSortBatch` /
     `RadiusSort512` / `RadiusMrg4` 各 0 次 ⇒ 没有 `v2061` 的 Sort32 机身
  C. `op_host/radius.cpp` md5 == `44e286f743…`（= `v2066`，含 c6 的 `csr_shaped` 分支）
     **且** 里面 `cap = wide_axis ? block_dim : 20`（`cap = 20` 保留，**没有 `v2064` 的 `bd8`/`cap=8`**）
     且 `op_kernel/radius_tiling.h` / `tiling_key_radius.h` 与 `v2058` 逐字节相同
  D. `haloG` 被强制 `false`：`bool haloG = false;` 恰 1 次、`bool haloG = (DD == 2)` 0 次
     （T9/T10 口径；`haloG=true` 在 c4 上 +7.7 µs）
  E. kW 档三件套在本包里：`Process()` 的 `k%8!=0` 预试、`RadiusUbDirect` 兜底臂的
     `(!FP16 && DD == 2)`、CSR 段里的 `rst`/`stOff`/`gST`
  F. 结构账：4 文件 < 399,360 B、CRLF = 0、`RadiusSortBatch` 全 0、
     `FPGATE_LAND` shim 恰 1 处、CORE 段两个哨兵各 1 次

用法：python -X utf8 -B build/v2071_gate/verify_v2071_clean.py
"""
import hashlib
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

NEW = "v2071-c6-c3-base"
OLD = "v2058-t8-halo2d-ycast"
FILES = ["op_host/radius.cpp", "op_kernel/radius_tiling.h",
         "op_kernel/tiling_key_radius.h", "op_kernel/radius.cpp"]
EXPECT = {
    "op_host/radius.cpp": "44e286f743",          # = v2066-c6-2dgrid（c6 csr_shaped 分支）
    "op_kernel/radius_tiling.h": "1036a15004",   # = v2058
    "op_kernel/tiling_key_radius.h": "afada4ae46",  # = v2058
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
    """与 build/v2065_t9_gate/strip_comments.py 同口径（只丢整行 //）。"""
    out = []
    for ln in text.split("\n"):
        if ln.lstrip().startswith("//"):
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

    # ---------------- F: 体积 / CRLF -------------------------------------------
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
                ok("%-34s md5 %s  %7d B" % (rel, md5[:10], len(b)))
        else:
            ok("%-34s md5 %s  %7d B" % (rel, md5[:10], len(b)))
    if tot >= LIMIT:
        bad("4-file %d B ≥ %d B" % (tot, LIMIT))
    else:
        ok("4-file 合计 %d B < %d B（余量 %d B）" % (tot, LIMIT, LIMIT - tot))

    kn = rd(os.path.join(pn, "op_kernel", "radius.cpp"))
    ko = rd(os.path.join(po, "op_kernel", "radius.cpp"))

    # ---------------- A: RadiusSmallDirect = 清白 T8 ---------------------------
    anc = "__aicore__ inline bool RadiusSmallDirect"
    n0, n1 = func_span(kn, anc)
    o0, o1 = func_span(ko, anc)
    bn, bo = kn[n0:n1], ko[o0:o1]
    sbn, sbo = strip_comments(bn), strip_comments(bo)
    ok("RadiusSmallDirect  去注释后 v2071 = %d 行 / %d B ; v2058 = %d 行 / %d B"
       % (sbn.count("\n") + 1, len(sbn.encode()), sbo.count("\n") + 1, len(sbo.encode())))
    if sbn != sbo:
        bad("RadiusSmallDirect 与 v2058 不逐字节相同（v2068 的压实补丁可能被带回）")
    else:
        ok("RadiusSmallDirect 与 v2058 逐字节相同（去注释口径）")
    if "tmpB" in sbn:
        bad("RadiusSmallDirect 体内出现 v2068 的 `tmpB` 槽")
    gm_n, gm_o = sbn.count("GatherMask"), sbo.count("GatherMask")
    if gm_n != gm_o:
        bad("GatherMask 计数 %d ≠ v2058 的 %d（v2068 多压一段）" % (gm_n, gm_o))
    else:
        ok("RadiusSmallDirect 体内 tmpB = 0、GatherMask = %d（= v2058，去注释口径）" % gm_n)

    # ---------------- B: RadiusUbDirect = 清白 T8 ------------------------------
    anc2 = "__aicore__ inline bool RadiusUbDirect"
    m0, m1 = func_span(kn, anc2)
    p0, p1 = func_span(ko, anc2)
    ub, ubo = kn[m0:m1], ko[p0:p1]
    sub_, subo = strip_comments(ub), strip_comments(ubo)
    ok("RadiusUbDirect     去注释后 v2071 = %d 行 / %d B ; v2058 = %d 行 / %d B"
       % (sub_.count("\n") + 1, len(sub_.encode()), subo.count("\n") + 1, len(subo.encode())))
    if sub_ != subo:
        bad("RadiusUbDirect 与 v2058 不逐字节相同")
    else:
        ok("RadiusUbDirect 与 v2058 逐字节相同（去注释口径）")
    for tok in ("Sort32", "RadiusSortBatch", "RadiusSort512", "RadiusMrg4"):
        if tok in sub_:
            bad("RadiusUbDirect 体内出现 `%s`" % tok)
    ok("RadiusUbDirect 体内 Sort32 / RadiusSortBatch / RadiusSort512 / RadiusMrg4 各 0 次")

    # ---------------- C: host cap = 20（无 v2064 的 bd8） ----------------------
    host = rd(os.path.join(pn, "op_host", "radius.cpp"))
    if "int32_t cap = wide_axis ? block_dim : 20;" not in host:
        bad("host 丢了 `cap = wide_axis ? block_dim : 20`")
    else:
        ok("host 保留 `int32_t cap = wide_axis ? block_dim : 20;`（cap = 20）")
    for tok in ("cap = 8", "bd8", "BD8"):
        if tok in host:
            bad("host 出现 v2064 的 `%s`" % tok)
    ok("host 内 `cap = 8` / `bd8` / `BD8` 各 0 次")
    if "((dtype_x == ge::DT_FLOAT) && (d == 2) && (n <= 8192) &&" not in host:
        bad("host 缺 c6 的 csr_shaped 分支（fp32 / d==2 / n<=8192）")
    else:
        ok("host 含 c6 csr_shaped 分支（fp32 ∧ d==2 ∧ n<=8192 ∧ 9<=k<=31）")
    if "(k >= 9) && (k <= 31)" not in host:
        bad("host 的 c6 分支缺 `9 <= k <= 31` 上界")
    else:
        ok("host 的 c6 分支带 `(k >= 9) && (k <= 31)` 上界")

    # ---------------- D: haloG 强制 false -------------------------------------
    n_false = kn.count("bool haloG = false;")
    n_expr = kn.count("bool haloG = (DD == 2)")
    if n_false != 1:
        bad("`bool haloG = false;` 出现 %d 次（应 1）" % n_false)
    if n_expr != 0:
        bad("`bool haloG = (DD == 2)` 出现 %d 次（应 0 —— T9/T10 口径）" % n_expr)
    if n_false == 1 and n_expr == 0:
        ok("haloG 被强制 `false`（恰 1 处，无 `(DD == 2)` 表达式）")

    # ---------------- E: kW 三件套 --------------------------------------------
    proc = "if (off == 0 && (kk & 7) != 0) {"
    if proc not in kn:
        bad("Process() 缺 kW 预试（`if (off == 0 && (kk & 7) != 0)`）")
    else:
        ok("Process() 有 kW 预试（`kk & 7 != 0` → `RadiusGlobalCSR<2,false>`）")
    fb = "if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {"
    if fb not in kn:
        bad("RadiusUbDirect 兜底臂缺 c6 例外 `(!USE_CSR || (!FP16 && DD == 2))`")
    else:
        ok("RadiusUbDirect 兜底臂带 c6 例外 `(!USE_CSR || (!FP16 && DD == 2))`")
    for tok in ("const bool kW = ((a.k & 7) != 0);", "const int32_t rst = kW ?",
                "const uint64_t stOff = o; if (kW) { o += stB; }", "gST.SetGlobalBuffer"):
        if tok not in kn:
            bad("CSR 段缺 kW 机制：`%s`" % tok[:50])
    ok("kW 机制四件（kW 门 / rst / stOff / gST）全在")

    # ---------------- F: CSR 区段 / 哨兵 / shim -------------------------------
    i = kn.index("// ============ [v2023]")
    j = kn.index("// ======== [CORE-END] ========")
    csr = kn[i:j]
    ok("CSR 区段 %d 行 / %d B" % (csr.count("\n") + 1, len(csr.encode())))
    for tok in ("RadiusSortBatch", "RadiusMrg4"):
        if tok in csr:
            bad("CSR 区段出现 `%s`" % tok)
    ok("CSR 区段内 RadiusSortBatch / RadiusMrg4 各 0 次")
    if kn.count("RadiusSortBatch") != 0:
        bad("全文件出现 RadiusSortBatch %d 次" % kn.count("RadiusSortBatch"))
    else:
        ok("全文件 RadiusSortBatch 0 次")
    n_shim = sum(1 for l in kn.split("\n") if l.strip() == "#if defined(FPGATE_LAND)")
    if n_shim != 1:
        bad("`#if defined(FPGATE_LAND)` 出现 %d 次（v2063 已前移，应恰 1）" % n_shim)
    else:
        ok("`#if defined(FPGATE_LAND)` 恰 1 处（v2063 的前移 shim）")
    for s in ("// ======== [CORE-BEGIN] ========", "// ======== [CORE-END] ========",
              "// ============== [v2032] 格首排池"):
        if kn.count(s) != 1:
            bad("哨兵 `%s` 出现 %d 次" % (s, kn.count(s)))
    ok("CORE 段两哨兵 + [v2032] 格首排池标记各 1 次")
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
    print("RESULT: PASS  （%s 清白：SmallDirect/UbDirect 逐字节同 T8、host 带 c6 分支且 cap=20、"
          "haloG=false、kW 三件套齐、4-file < %d B、CRLF 0）" % (NEW, LIMIT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
