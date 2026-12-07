# -*- coding: utf-8 -*-
"""Assemble `ops/radius/v2069-t10-combo/` (T10 submission candidate).

Architecture (clean base, ZERO T9 regressions)
----------------------------------------------
Base = `ops/radius/v2058-t8-halo2d-ycast/` **verbatim** for
  * `op_host/radius.cpp`        (md5 7183ffb1ed...)
  * `op_kernel/radius_tiling.h` (md5 1036a15004...)
  * `op_kernel/tiling_key_radius.h` (md5 afada4ae46...)
  * everything in `op_kernel/radius.cpp` that the three disjoint patches do not touch
    (in particular `RadiusUbDirect` = clean T8 `c6 = 219.7 us`, **no `v2061` Sort32 /
    no `RadiusSortBatch`**, and `RadiusSmallDirect`'s T8 `1024`-slot layout is the base
    onto which the `v2068` 3-stage compaction is grafted).

Three strictly disjoint, already-gated patches are applied to `op_kernel/radius.cpp`
(nothing else changes):
  P1 `v2063-c3-fast`    : the whole `RadiusTile4Scan` translation unit region
                          (c3 fixed-length 32-lane int32 pool + bitmask + end-of-segment
                          `GatherMask` + `Cast(int64<-int32)` + the moved `FPGATE_LAND`
                          Cast-shim order).  Region = `// ===================== [v2007 ...`
                          .. `// 一个核负责的查询区间 [q0, q1)`  **plus** the old
                          `[v809]` shim block, which v2063 replaced by a one-line stub.
  P2 `v2068-us4-fast`   : `RadiusSmallDirect` (3-stage pipelined compaction).
  P3 `v2067-c4c5-2x`    : the CSR section, i.e. `// ============ [v2023]` .. the
                          `// ======== [CORE-END] ========` marker
                          (`struct RadiusCsrUB` .. end of `RadiusGlobalCSR`).

After assembly the kernel is comment-stripped with
`build/v2065_t9_gate/strip_comments.py` (preserves `// ====` banners and the
`[v2032]` marker the CSR unit gate slices on).

Outputs
-------
  ops/radius/v2069-t10-combo/{op_host,op_kernel}/...   (4 files, CRLF = 0)
  build/v2069_t10_gate/_v2069_unstripped.cpp           (pre-strip snapshot, evidence)

Usage: python -X utf8 -B build/v2069_t10_gate/make_combo.py
"""
import hashlib
import io
import os
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OPS = ROOT / "ops" / "radius"

BASE = OPS / "v2058-t8-halo2d-ycast"
P1 = OPS / "v2063-c3-fast"
P2 = OPS / "v2068-us4-fast"
P3 = OPS / "v2067-c4c5-2x"
DST = OPS / "v2069-t10-combo"

K = "op_kernel/radius.cpp"
HOST = "op_host/radius.cpp"
TIL = "op_kernel/radius_tiling.h"
KEY = "op_kernel/tiling_key_radius.h"

# expected md5 of the three 100%-verbatim T8 files
MD5_EXPECT = {
    HOST: "7183ffb1ed",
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
A_P2_START = "template <int DD, bool FP16>\n__aicore__ inline bool RadiusSmallDirect"
A_P2_END = "template <int DD, bool FP16>\n__aicore__ inline bool RadiusRunSegVec"
A_P3_START = "// ============ [v2023]"
A_P3_END = "// ======== [CORE-END] ========"


def rd(p):
    return io.open(str(p), encoding="utf-8", newline="").read()


def span(text, start, end, what):
    """Return (i, j) with text[i:j] starting at `start` and ending just before `end`."""
    n = text.count(start)
    assert n == 1, "%s: start anchor hit %d times" % (what, n)
    i = text.index(start)
    m = text.count(end, i)
    assert m >= 1, "%s: end anchor not found after start" % what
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


def main():
    base = rd(BASE / K)
    p1 = rd(P1 / K)
    p2 = rd(P2 / K)
    p3 = rd(P3 / K)
    for nm, t in (("base", base), ("v2063", p1), ("v2068", p2), ("v2067", p3)):
        assert "\r\n" not in t, nm + " has CRLF"

    # ---------------- P1: RadiusTile4Scan region (+ the moved [v809] shim) ----------
    bi, bj = span(base, A_P1_START, A_P1_END, "P1/base")
    ci, cj = span(p1, A_P1_START, A_P1_END, "P1/v2063")
    old_p1 = base[bi:bj]
    new_p1 = p1[ci:cj]
    assert "RadiusTile4Scan" in old_p1 and "RadiusTile4Scan" in new_p1
    # v2063 region must bring its own (moved) FPGATE_LAND shim
    assert "#if defined(FPGATE_LAND)" in new_p1, "v2063 region lost the moved shim"
    assert old_p1.count("#if defined(FPGATE_LAND)") == 0, "base grew a shim inside P1 region"

    # ---------------- P2: RadiusSmallDirect ----------------------------------------
    bi2, bj2 = span(base, A_P2_START, A_P2_END, "P2/base")
    ci2, cj2 = span(p2, A_P2_START, A_P2_END, "P2/v2068")
    old_p2 = base[bi2:bj2]
    new_p2 = p2[ci2:cj2]
    assert "RadiusSmallDirect" in old_p2 and "RadiusSmallDirect" in new_p2

    # ---------------- P3: CSR section ----------------------------------------------
    bi3, bj3 = span(base, A_P3_START, A_P3_END, "P3/base")
    ci3, cj3 = span(p3, A_P3_START, A_P3_END, "P3/v2067")
    old_p3 = base[bi3:bj3]
    new_p3 = p3[ci3:cj3]
    for k in ("struct RadiusCsrUB", "RadiusCsrPrefixVec", "RadiusGlobalCSR"):
        assert k in new_p3, "v2067 CSR region missing " + k
    assert new_p3.rstrip().endswith("#endif  // RADIUS_HAVE_VEC"), \
        "v2067 CSR region tail is not `#endif  // RADIUS_HAVE_VEC`"
    # the v2067 CSR section must contain no Sort32-in-RadiusUbDirect style code
    for bad in ("RadiusSortBatch", "RadiusMrg4"):
        assert bad not in new_p3, bad + " leaked into the CSR section"

    # ---------------- assemble (single pass over original base text) ----------------
    assert bi < bi2 < bi3 and bj < bi2 and bj2 < bi3, "regions not disjoint / unordered"
    out = []
    out.append(base[:bi])            # header + everything before [v2007]
    out.append(new_p1)               # P1
    out.append(base[bj:bi2])         # `// 一个核负责...` .. up to RadiusSmallDirect
    out.append(new_p2)               # P2
    out.append(base[bj2:bi3])        # RadiusRunSegVec .. up to the CSR banner
    out.append(new_p3)               # P3
    out.append(base[bj3:])           # CORE-END .. EOF
    merged = "".join(out)

    # the old [v809] shim block (now AFTER the P1 end anchor) must be replaced by the stub
    assert merged.count(A_P1_SHIM) == 1, "old [v809] shim block hit %d times" % merged.count(A_P1_SHIM)
    old_shim_block = merged[merged.index(A_P1_SHIM):]
    old_shim_block = old_shim_block[:old_shim_block.index("\n#endif\n") + len("\n#endif\n")]
    merged = merged.replace(old_shim_block, A_P1_STUB, 1)
    # count *directives*, not mentions inside prose comments
    n_gate = sum(1 for l in merged.split("\n") if l.strip() == "#if defined(FPGATE_LAND)")
    assert n_gate == 1, "expected exactly one FPGATE_LAND shim (the moved one), got %d" % n_gate

    # ---------------- post-conditions ----------------------------------------------
    assert "\r\n" not in merged
    assert merged.count("RadiusSortBatch") == 0, "RadiusSortBatch leaked in"
    assert merged.count("__aicore__ inline bool RadiusUbDirect") == 1
    # RadiusUbDirect must be 100% verbatim T8 (no Sort32 / SortBatch inside)
    u0, u1 = brace_span(merged, "__aicore__ inline bool RadiusUbDirect", "RadiusUbDirect")
    ub = merged[u0:u1]
    assert "Sort32" not in ub, "Sort32 appeared inside RadiusUbDirect"
    assert "RadiusSortBatch" not in ub, "RadiusSortBatch appeared inside RadiusUbDirect"
    b_u0, b_u1 = brace_span(base, "__aicore__ inline bool RadiusUbDirect", "base RadiusUbDirect")
    assert ub == base[b_u0:b_u1], "RadiusUbDirect differs from v2058"
    # the three patched regions are byte-identical to their sources
    assert new_p1 in merged and new_p2 in merged and new_p3 in merged
    # the untouched middle sections must also be byte-identical to base
    assert merged.count("RadiusCsrGatherTab") == 2, "RadiusCsrGatherTab count"
    assert merged.count("RadiusCsrCidPlanesF") == 4, "RadiusCsrCidPlanesF count"
    assert merged.count("RadiusCsrPrefixVec") == 3, "RadiusCsrPrefixVec count"
    # every `[CORE-BEGIN]`/`[CORE-END]` sentinel survives exactly once
    assert merged.count("// ======== [CORE-BEGIN] ========") == 1
    assert merged.count("// ======== [CORE-END] ========") == 1
    assert merged.count("// ============== [v2032]") == 1

    # ---------------- write unstripped snapshot ------------------------------------
    HERE.mkdir(parents=True, exist_ok=True)
    raw_out = HERE / "_v2069_unstripped.cpp"
    with io.open(str(raw_out), "w", encoding="utf-8", newline="\n") as f:
        f.write(merged)
    print("[OK] unstripped  %s  %d B" % (raw_out.relative_to(ROOT), len(merged.encode("utf-8"))))

    # ---------------- strip comments into the package ------------------------------
    DST.mkdir(parents=True, exist_ok=True)
    (DST / "op_kernel").mkdir(parents=True, exist_ok=True)
    (DST / "op_host").mkdir(parents=True, exist_ok=True)
    for rel in (HOST, TIL, KEY):
        dst = DST / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes((BASE / rel).read_bytes())

    strip = ROOT / "build/v2065_t9_gate/strip_comments.py"
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(strip),
                        str(raw_out), str(DST / K)], cwd=str(ROOT))
    if r.returncode != 0:
        raise SystemExit("strip_comments.py failed")

    # ---------------- final audit ---------------------------------------------------
    print("\n---- final audit ----")
    tot = 0
    for rel in (HOST, TIL, KEY, K):
        b = (DST / rel).read_bytes()
        tot += len(b)
        md5 = hashlib.md5(b).hexdigest()[:10]
        crlf = b.count(b"\r\n")
        print("  %-34s %8d B  md5=%s  CRLF=%d" % (rel, len(b), md5, crlf))
        assert crlf == 0, rel + " has CRLF"
        if rel in MD5_EXPECT:
            assert md5 == MD5_EXPECT[rel], "%s md5 %s != %s" % (rel, md5, MD5_EXPECT[rel])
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
    print("  CORE sentinels + [v2032] marker + all 5 key symbols present: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
