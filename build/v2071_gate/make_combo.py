# -*- coding: utf-8 -*-
"""Assemble `ops/radius/v2071-c6-c3-base/` (T11 candidate: c6 2D-grid CSR + c3 fast, clean T8 rest).

Architecture (clean base, ZERO v2068 regression)
------------------------------------------------
Base = `ops/radius/v2058-t8-halo2d-ycast/` **verbatim** for
  * `op_kernel/radius_tiling.h`      (md5 1036a15004...)
  * `op_kernel/tiling_key_radius.h`  (md5 afada4ae46...)
  * everything in `op_kernel/radius.cpp` that the patches below do not touch
    — in particular **`RadiusSmallDirect` = clean T8** (the `v2068` 3-stage `oRAW`/`tmpB`
    compaction is NOT applied: T10 judge proved it regresses c1/c7/c8 by +0.27..+0.50 us)
    and **`RadiusUbDirect` = clean T8** (no v2061 Sort32).

Two disjoint, already-gated patches are applied to `op_kernel/radius.cpp`:
  P1 `v2063-c3-fast`    : the whole `RadiusTile4Scan` translation unit region
                          (c3 fixed-length 32-lane int32 pool + bitmask + end-of-segment
                          `GatherMask` + `Cast(int64<-int32)` + the moved `FPGATE_LAND`
                          Cast-shim order).  Region = `// ===================== [v2007 ...`
                          .. `// 一个核负责的查询区间 [q0, q1)`  **plus** the old
                          `[v809]` shim block, which v2063 replaced by a one-line stub.
  P3 `v2066-c6-2dgrid`   : the CSR section, i.e. `// ============ [v2023]` .. the
                          `// ======== [CORE-END] ========` marker
                          (`struct RadiusCsrUB` .. end of `RadiusGlobalCSR`), which brings
                          (a) `v2062` S1/S2/S4 + Stage-3 Hillis-Steele `RadiusCsrPrefixVec`,
                          (b) the `kW` (`k % 8 != 0`) staging + compaction write-back,
                          (c) the host `csr_shaped` c6 disjunct (`op_host/radius.cpp`).
                          Two **out-of-region** semantic lines of v2066 are also taken:
                          (d) the `RadiusUbDirect` fallback arm gains `(!FP16 && DD == 2)`,
                          (e) `Process()` gains the pre-try kW dispatch for `k % 8 != 0`.

`haloG` is forced to `false` inside `RadiusGlobalCSR` exactly as in T9/T10:
  `bool haloG = false;   // [v2065 T9] 关闭 2D Halo（9n scatter 税）`
  Rationale (verified below): with `haloG = false` the budget check takes the *same*
  halo-free branch it already took whenever the halo did not fit, so the engage/decline
  set of all 30 gate cases is unchanged; and T8->T9/T10 proved it saves 5.4-7.7 us on c4.

After assembly the kernel is comment-stripped with
`build/v2065_t9_gate/strip_comments.py` (preserves `// ====` banners and the
`[v2032]` marker the CSR unit gate slices on).

Outputs
-------
  ops/radius/v2071-c6-c3-base/{op_host,op_kernel}/...   (4 files, CRLF = 0)
  build/v2071_gate/_v2071_unstripped.cpp                (pre-strip snapshot, evidence)

Usage: python -X utf8 -B build/v2071_gate/make_combo.py
"""
import hashlib
import io
import os
import pathlib
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OPS = ROOT / "ops" / "radius"

BASE = OPS / "v2058-t8-halo2d-ycast"
P1 = OPS / "v2063-c3-fast"
P3 = OPS / "v2066-c6-2dgrid"
DST = OPS / "v2071-c6-c3-base"

K = "op_kernel/radius.cpp"
HOST = "op_host/radius.cpp"
TIL = "op_kernel/radius_tiling.h"
KEY = "op_kernel/tiling_key_radius.h"

# files copied 100% verbatim: TIL/KEY from the T8 base, HOST from v2066 (adds csr_shaped c6)
COPY_FROM = {TIL: BASE, KEY: BASE, HOST: P3}
MD5_EXPECT = {
    HOST: "44e286f743",
    TIL: "1036a15004",
    KEY: "afada4ae46",
}

# ------------------------------------------------------------------ anchors
A_P1_START = "// ===================== [v2007"
A_P1_END = "// 一个核负责的查询区间 [q0, q1)"
A_P1_SHIM = ("// ===== [v809] 本地门禁 shim 补丁（只对本地 shim 生效，真机不编）"
             "—— 抄 v580 L1209-1223 =====\n")
A_P1_STUB = ("// ===== [v809] 本地门禁 shim 补丁 —— [v2063] 已前移到 "
             "`RadiusTile4Scan` 之前（见上）=====\n")
A_P3_START = "// ============ [v2023]"
A_P3_END = "// ======== [CORE-END] ========"

# out-of-region semantic lines taken from v2066
A_FB_OLD = "    if constexpr (!SMALL_US && !USE_CSR) {\n"
A_FB_NEW = "    // [v2066] `USE_CSR=1` 里唯一保留 UbDirect 的实例"
A_FB_NEW_TAIL = "    if constexpr (!SMALL_US && (!USE_CSR || (!FP16 && DD == 2))) {\n"
A_PROC_OLD = "    if (off == 0 && (kk & 7) == 0) {\n"
A_PROC_NEW = "    // [v2066] kW 档（k%8 != 0，c6）：上面那条"

# haloG forced off (identical spelling to T9/T10 / v2067)
HALO_NEW = "    bool haloG = false;                                               // [v2065 T9] 关闭 2D Halo（9n scatter 税）"


def rd(p):
    return io.open(str(p), encoding="utf-8", newline="").read()


def span(text, start, end, what):
    """Return (i, j) with text[i:j] starting at `start` and ending just before `end`."""
    n = text.count(start)
    assert n == 1, "%s: start anchor hit %d times" % (what, n)
    i = text.index(start)
    assert text.count(end, i) >= 1, "%s: end anchor not found after start" % what
    j = text.index(end, i)
    assert i < j
    return i, j


def brace_span(text, start_anchor, what):
    """Span of the function whose definition begins at `start_anchor` (brace matched)."""
    i = text.index(start_anchor)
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
    raise AssertionError("%s: unbalanced braces" % what)


def strip_line_comments(text):
    """Same scope as build/v2065_t9_gate/strip_comments.py (drop full-line // only)."""
    out = []
    for ln in text.split("\n"):
        s = ln.lstrip()
        if s.startswith("//") and not re.match(r"^\s*//\s*=+", ln) \
                and not s.startswith("// ============== [v2032]"):
            continue
        out.append(ln)
    return "\n".join(out)


def main():
    base = rd(BASE / K)
    p1 = rd(P1 / K)
    p3 = rd(P3 / K)
    for nm, t in (("base", base), ("v2063", p1), ("v2066", p3)):
        assert "\r\n" not in t, nm + " has CRLF"

    # ---------------- P1: RadiusTile4Scan region (+ the moved [v809] shim) ----------
    bi, bj = span(base, A_P1_START, A_P1_END, "P1/base")
    ci, cj = span(p1, A_P1_START, A_P1_END, "P1/v2063")
    old_p1 = base[bi:bj]
    new_p1 = p1[ci:cj]
    assert "RadiusTile4Scan" in old_p1 and "RadiusTile4Scan" in new_p1
    assert "#if defined(FPGATE_LAND)" in new_p1, "v2063 region lost the moved shim"
    assert old_p1.count("#if defined(FPGATE_LAND)") == 0, "base grew a shim inside P1 region"

    # ---------------- P3: CSR section (with haloG forced off) ----------------------
    bi3, bj3 = span(base, A_P3_START, A_P3_END, "P3/base")
    ci3, cj3 = span(p3, A_P3_START, A_P3_END, "P3/v2066")
    old_p3 = base[bi3:bj3]
    new_p3 = p3[ci3:cj3]
    for k in ("struct RadiusCsrUB", "RadiusCsrPrefixVec", "RadiusGlobalCSR"):
        assert k in new_p3, "v2066 CSR region missing " + k
    assert new_p3.rstrip().endswith("#endif  // RADIUS_HAVE_VEC"), \
        "v2066 CSR region tail is not `#endif  // RADIUS_HAVE_VEC`"
    for bad in ("RadiusSortBatch", "RadiusMrg4"):
        assert bad not in new_p3, bad + " leaked into the CSR section"

    # --- haloG: v2066 ships `(DD == 2) && (9n <= 2^24)`; force false like T9/T10 ----
    n_halo = sum(1 for l in new_p3.split("\n") if l.startswith("    bool haloG = (DD == 2)"))
    assert n_halo == 1, "expected exactly one `bool haloG = (DD == 2)` in CSR region, got %d" % n_halo
    lines = new_p3.split("\n")
    for i, l in enumerate(lines):
        if l.startswith("    bool haloG = (DD == 2)"):
            lines[i] = HALO_NEW
    new_p3_off = "\n".join(lines)
    assert "bool haloG = (DD == 2)" not in new_p3_off
    assert new_p3_off.count("bool haloG = false;") == 1

    # ---------------- assemble -----------------------------------------------------
    assert bi < bi3 and bj < bi3, "regions not disjoint / unordered"
    out = []
    out.append(base[:bi])            # header + everything before [v2007]
    out.append(new_p1)               # P1
    out.append(base[bj:bi3])         # `// 一个核负责...` .. up to the CSR banner
    out.append(new_p3_off)           # P3 (haloG = false)
    out.append(base[bj3:])           # CORE-END .. EOF
    merged = "".join(out)

    # the old [v809] shim block (now AFTER the P1 end anchor) must be replaced by the stub
    assert merged.count(A_P1_SHIM) == 1, "old [v809] shim block hit %d times" % merged.count(A_P1_SHIM)
    old_shim_block = merged[merged.index(A_P1_SHIM):]
    old_shim_block = old_shim_block[:old_shim_block.index("\n#endif\n") + len("\n#endif\n")]
    merged = merged.replace(old_shim_block, A_P1_STUB, 1)
    n_gate = sum(1 for l in merged.split("\n") if l.strip() == "#if defined(FPGATE_LAND)")
    assert n_gate == 1, "expected exactly one FPGATE_LAND shim (the moved one), got %d" % n_gate

    # ---------------- out-of-region semantic lines from v2066 ----------------------
    # (d) RadiusUbDirect fallback arm: `!USE_CSR` -> `(!USE_CSR || (!FP16 && DD == 2))`
    fi = p3.index(A_FB_NEW)
    fj = p3.index(A_FB_NEW_TAIL, fi) + len(A_FB_NEW_TAIL)
    new_fb = p3[fi:fj]
    assert merged.count(A_FB_OLD) == 1, "fallback arm anchor hit %d times" % merged.count(A_FB_OLD)
    merged = merged.replace(A_FB_OLD, new_fb, 1)

    # (e) Process(): pre-try the kW dispatch before the `k % 8 == 0` CSR block
    pi_ = p3.index(A_PROC_NEW)
    pj_ = p3.index(A_PROC_OLD, pi_)
    new_proc = p3[pi_:pj_]
    assert new_proc.count("RadiusGlobalCSR<2, false>") == 1
    assert merged.count(A_PROC_OLD) == 1, "Process CSR anchor hit %d times" % merged.count(A_PROC_OLD)
    merged = merged.replace(A_PROC_OLD, new_proc + A_PROC_OLD, 1)

    # ---------------- post-conditions ----------------------------------------------
    assert "\r\n" not in merged
    assert merged.count("RadiusSortBatch") == 0, "RadiusSortBatch leaked in"
    assert merged.count("__aicore__ inline bool RadiusUbDirect") == 1
    assert merged.count("__aicore__ inline bool RadiusSmallDirect") == 1
    assert "bool haloG = false;" in merged and "bool haloG = (DD == 2)" not in merged

    # RadiusUbDirect must be 100% verbatim T8
    u0, u1 = brace_span(merged, "__aicore__ inline bool RadiusUbDirect", "RadiusUbDirect")
    ub = merged[u0:u1]
    assert "Sort32" not in ub, "Sort32 appeared inside RadiusUbDirect"
    assert ub == base[brace_span(base, "__aicore__ inline bool RadiusUbDirect", "b")[0]:
                      brace_span(base, "__aicore__ inline bool RadiusUbDirect", "b")[1]], \
        "RadiusUbDirect differs from v2058"

    # RadiusSmallDirect must be 100% verbatim T8 (no v2068 oRAW/tmpB compaction)
    s0, s1 = brace_span(merged, "__aicore__ inline bool RadiusSmallDirect", "RadiusSmallDirect")
    sb = merged[s0:s1]
    bs = brace_span(base, "__aicore__ inline bool RadiusSmallDirect", "b")
    assert sb == base[bs[0]:bs[1]], "RadiusSmallDirect differs from v2058"
    # `oRAW`/`oRAWH` are legitimate T8 buffer names; only the v2068-only `tmpB` slot is banned.
    assert "tmpB" not in sb, "v2068 token `tmpB` appeared inside RadiusSmallDirect"
    n_gm_new = merged[s0:s1].count("GatherMask")
    n_gm_base = base[bs[0]:bs[1]].count("GatherMask")
    assert n_gm_new == n_gm_base, \
        "GatherMask count %d != v2058 %d (v2068 silences one more compaction stage)" % (n_gm_new, n_gm_base)

    # the patched regions are byte-identical to their sources
    assert new_p1 in merged
    assert new_p3_off in merged
    # sentinels / symbol counts
    assert merged.count("// ======== [CORE-BEGIN] ========") == 1
    assert merged.count("// ======== [CORE-END] ========") == 1
    assert merged.count("// ============== [v2032]") == 1
    assert merged.count("RadiusCsrGatherTab") == 2, "RadiusCsrGatherTab count"
    assert merged.count("RadiusCsrCidPlanesF") == 4, "RadiusCsrCidPlanesF count"
    assert merged.count("RadiusCsrPrefixVec") == 3, "RadiusCsrPrefixVec count"
    # kW machinery present
    for tok in ("kW", "rst", "stOff", "gST"):
        assert tok in merged, "kW token `%s` missing" % tok

    # ---------------- write unstripped snapshot ------------------------------------
    HERE.mkdir(parents=True, exist_ok=True)
    raw_out = HERE / "_v2071_unstripped.cpp"
    with io.open(str(raw_out), "w", encoding="utf-8", newline="\n") as f:
        f.write(merged)
    print("[OK] unstripped  %s  %d B" % (raw_out.relative_to(ROOT), len(merged.encode("utf-8"))))

    # ---------------- strip comments into the package ------------------------------
    DST.mkdir(parents=True, exist_ok=True)
    for rel, srcpkg in COPY_FROM.items():
        dst = DST / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((srcpkg / rel).read_bytes())

    strip = ROOT / "build/v2065_t9_gate/strip_comments.py"
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(strip),
                        str(raw_out), str(DST / K)], cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("strip_comments.py failed")

    # ---------------- final audit ---------------------------------------------------
    print("\n---- final audit ----")
    tot = 0
    for rel in (K, HOST, TIL, KEY):
        b = (DST / rel).read_bytes()
        tot += len(b)
        md5 = hashlib.md5(b).hexdigest()
        crlf = b.count(b"\r\n")
        print("  %-34s %7d B  md5=%s  CRLF=%d" % (rel, len(b), md5, crlf))
        assert crlf == 0, rel + " has CRLF"
        if rel in MD5_EXPECT:
            assert md5[:10] == MD5_EXPECT[rel], "%s md5 %s != %s" % (rel, md5, MD5_EXPECT[rel])
    print("  TOTAL 4-file = %d B  (limit 399,360 B, margin %d B)  = %.1f KB"
          % (tot, 399360 - tot, tot / 1024.0))
    assert tot < 399360, "4-file total exceeds 399,360 B"

    kern = rd(DST / K)
    assert "// ======== [CORE-BEGIN] ========" in kern
    assert "// ======== [CORE-END] ========" in kern
    assert "// ============== [v2032]" in kern
    for k in ("RadiusTile4Scan", "RadiusSmallDirect", "RadiusGlobalCSR",
              "RadiusCsrPrefixVec", "RadiusUbDirect"):
        assert k in kern, k
    assert kern.count("bool haloG = false;") == 1
    print("  CORE sentinels + [v2032] marker + all 5 key symbols + haloG=false: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
