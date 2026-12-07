# -*- coding: utf-8 -*-
"""Assemble ops/radius/v2072-t11-combo/ = v2071-c6-c3-base + ONE orthogonal change:
weighted equal-query-count 40-core partition in `RadiusGlobalCSR` Stage 5
(taken from v2070-csr-part, adapted to keep v2071's kW mode + v2062 clean inner loop).

Only op_kernel/radius.cpp is touched. host / tiling headers stay byte-identical to v2071.
Writes UTF-8 with newline='\n'  => CRLF = 0.
"""
import hashlib
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PKG = ROOT / "ops" / "radius" / "v2072-t11-combo"
KER = PKG / "op_kernel" / "radius.cpp"
BASE = ROOT / "ops" / "radius" / "v2071-c6-c3-base"

t = KER.read_text(encoding="utf-8")
assert "\r\n" not in t

# ---------------------------------------------------------------- P1: Stage-5 partition
OLD_PART = (
    "    const int32_t cB = S * (int32_t)a.bid / 40, cE = S * (int32_t)(a.bid + 1) / 40;\n"
)
NEW_PART = (
    "    // ===== [v2072 · L2] 40 核按**查询数**均衡分区（父包 `S*bid/40` 按格号均分 ⇒ 偏斜点云结构性失衡）=====\n"
    "    //   `u.qOff[0..S]` = 40 核共见的全局查询前缀（Stage 3 造、`qOff[S] == m`）。\n"
    "    //   本核拥有排序位置 [Q0i, Q1i)，二分定位覆盖它的格区间 [cB, cE)，每格只处理交集段。\n"
    "    //   格可被 2 核共享：装池只读（重复读无害），写回按 `qif` 里的**全局查询号 qi** ⇒ 行/cnt 槽互不相交。\n"
    "    //   零额外 SyncAll、零 GM 工作区、零 UB 增量（2 次 UB 内二分 + 每格 2 条标量读）。\n"
    "    const int32_t Q0i = (int32_t)((int64_t)m * (int64_t)a.bid / (int64_t)a.bn);\n"
    "    const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);\n"
    "    int32_t cB = 0, cE = 0;\n"
    "    {\n"
    "        int32_t lo = 0, hi = S;                       // 首个 qOff[c+1] > Q0i（= 含 Q0i 的格）\n"
    "        while (lo < hi) {\n"
    "            const int32_t mid = (lo + hi) >> 1;\n"
    "            if (u.qOff.GetValue((uint32_t)(mid + 1)) > Q0i) { hi = mid; } else { lo = mid + 1; }\n"
    "        }\n"
    "        cB = lo;\n"
    "        lo = 0; hi = S;                               // 首个 qOff[c] >= Q1i（= 第一个无交的格）\n"
    "        while (lo < hi) {\n"
    "            const int32_t mid = (lo + hi) >> 1;\n"
    "            if (u.qOff.GetValue((uint32_t)mid) >= Q1i) { hi = mid; } else { lo = mid + 1; }\n"
    "        }\n"
    "        cE = lo;\n"
    "    }\n"
)

# inner-loop head: clamp to the owned query sub-range [qLo, qHi)
OLD_QN = (
    "        const int32_t qn = u.qOff.GetValue((uint32_t)(c + 1)) - u.qOff.GetValue((uint32_t)c);\n"
    "        if (qn <= 0) { continue; }\n"
)
NEW_QN = (
    "        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);\n"
    "        const int32_t cHi = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));\n"
    "        const int32_t qLo = (cLo > Q0i) ? cLo : Q0i;   // 本核在该格的全局查询起点（含）\n"
    "        const int32_t qHi = (cHi < Q1i) ? cHi : Q1i;   // 全局查询终点（不含）\n"
    "        const int32_t qn  = qHi - qLo;                 // 本核在该格要处理的查询数\n"
    "        if (qn <= 0) { continue; }\n"
    "#ifdef RADIUS_PROBE\n"
    "        RadiusProbeHook(11, qn);                       // [v2072] 分区均衡度：本核 Stage-5 实处理查询数\n"
    "#endif\n"
)

OLD_QB = "                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;\n"
NEW_QB = "                const int32_t qbase = qLo + qp;\n"

n = t.count(OLD_PART); assert n == 1, n
t = t.replace(OLD_PART, NEW_PART, 1)
n = t.count(OLD_QN); assert n == 1, n
t = t.replace(OLD_QN, NEW_QN, 1)
n = t.count(OLD_QB); assert n == 4, n
t = t.replace(OLD_QB, NEW_QB)

# qOff[c] must no longer be read as a base offset anywhere in Stage 5
assert "u.qOff.GetValue((uint32_t)c) + qp" not in t
assert t.count("u.qOff.GetValue") == 4, t.count("u.qOff.GetValue")

KER.write_text(t, encoding="utf-8", newline="\n")
raw = KER.read_bytes()
assert b"\r\n" not in raw, "CRLF!"

files = sorted(p for p in PKG.rglob("*") if p.is_file())
tot = sum(p.stat().st_size for p in files)
print("PACKAGE:")
for p in files:
    b = p.read_bytes()
    print("  %-52s %8d  CRLF=%d  md5=%s" % (str(p.relative_to(PKG)), len(b), b.count(b"\r\n"),
                                            hashlib.md5(b).hexdigest()[:12]))
print("TOTAL 4-file bytes = %d   (limit 399360)" % tot)
print("kernel kernel.cpp bytes = %d" % len(raw))
