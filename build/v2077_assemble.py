#!/usr/bin/env python3
"""Assemble ops/radius/v2077-t12-combo by combining:
  - Base: v2076-c4c5-design-a (v2074 x-slab DMA + TbB 4->8 + A1 batched GatherMask/Cast)
  - + v2072-t11-combo: Stage 5 equal-query-count 40-core partition (Q0i/Q1i binary search)
  - + v2073-c3-na4: c3 RadiusTile4Scan na=2->4 fp16 speedup + WSLOT4 2048->1024
"""
import hashlib
import pathlib
import shutil
import sys

ROOT = pathlib.Path("ops/radius")
P_BASE = ROOT / "v2076-c4c5-design-a"
P_71   = ROOT / "v2071-c6-c3-base"
P_72   = ROOT / "v2072-t11-combo"
P_73   = ROOT / "v2073-c3-na4"
P_OUT  = ROOT / "v2077-t12-combo"

FILES = [
    "op_host/radius.cpp",
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
    "op_kernel/radius.cpp",
]

print("=== Input MD5 check ===")
for f in FILES:
    hs = []
    for p in [P_71, P_72, P_73, P_BASE]:
        h = hashlib.md5((p / f).read_bytes()).hexdigest()[:8]
        hs.append(f"{p.name.split('-')[0]}={h}")
    print(f"{f:32s}  " + "  ".join(hs))

# Verify the 3 non-kernel files are identical across all 4 packages
for f in FILES[:3]:
    b0 = (P_71 / f).read_bytes()
    for p in [P_72, P_73, P_BASE]:
        assert (p / f).read_bytes() == b0, f"Mismatch in {f} for {p.name}"
print("Non-kernel files identical across all 4 packages: OK")

if P_OUT.exists():
    shutil.rmtree(P_OUT)
(P_OUT / "op_host").mkdir(parents=True)
(P_OUT / "op_kernel").mkdir(parents=True)

for f in FILES[:3]:
    shutil.copy2(P_BASE / f, P_OUT / f)

src = (P_BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8")

def replace_once(text: str, old: str, new: str, label: str) -> str:
    cnt = text.count(old)
    if cnt != 1:
        raise RuntimeError(f"[{label}] expected 1 match, got {cnt}")
    print(f"Applied {label}: OK")
    return text.replace(old, new, 1)

# --- Patch 1: v2073-c3-na4 (RadiusTile4Scan na=2->4 fp16) ---
src = replace_once(
    src,
    """        const uint32_t oD2B  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oTTB  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oSEL  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oMK4  = cur; cur = ((cur + 576u + 63u) & ~63u);""",
    """        // [v2073] `d2b`/`ttb` 保持 2*NBu 个 float（= 16 384 B）不动：一维 `tbMax` 门保证
        //   `mcnt = na * al <= 2*NBu`（float 链）/ `mcntH <= 4*NBu` 个 half（fp16 链），
        //   而 half 一个只占 2 B ⇒ 4*NBu 个 half 正好还是 16 384 B，与 `d2b`/`ttb` 同址共用。
        const uint32_t oD2B  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        const uint32_t oTTB  = cur; cur = ((cur + 2u * NBu * 4u + 63u) & ~63u);
        // [v2073] 每查询一份候选下标（`selt`/`sel2`，NBu 个 uint32）⇒ 4 个查询要 4*NBu。
        const uint32_t oSEL  = cur; cur = ((cur + 4u * NBu * 4u + 63u) & ~63u);
        // [v2073] 每查询掩码 `al` bit，4 个查询 ⇒ 4*al/8 = 1024 B（al=2048 的满载块）。
        const uint32_t oMK4  = cur; cur = ((cur + 1024u + 63u) & ~63u);""",
    "v2073_ub_offsets",
)

src = replace_once(
    src,
    """        // ================= [v2063 · 本包唯一变量] 命中池 + 位掩码 + 整行装配暂存 =================
        const uint32_t WSLOT4 = 2048u;""",
    """        // ================= [v2063 · 本包唯一变量] 命中池 + 位掩码 + 整行装配暂存 =================
        // [v2073] WSLOT4 2048 -> 1024：本函数已保证 `kk <= 32`、`qchunk <= 32` ⇒ `cnslot <= 1024`，
        //   16 384 B 的整行暂存本来就是 2 倍冗余 ⇒ 缩到 1024 释放 16 384 B，正好买下 oSEL 的加倍。
        const uint32_t WSLOT4 = 1024u;""",
    "v2073_wslot4",
)

src = replace_once(
    src,
    """        LocalTensor<uint8_t>  mk4  (TPosition::VECCALC, oMK4, 576u);""",
    """        LocalTensor<uint8_t>  mk4  (TPosition::VECCALC, oMK4, 1024u);""",
    "v2073_mk4_tensor",
)

src = replace_once(
    src,
    """                const uint32_t tbc = (uint32_t)(4096u / al);
                const uint32_t tbMax = (tbc < 1u) ? 1u : ((tbc < 2u) ? tbc : 2u);""",
    """                // ===== [v2073 · 本包唯一机制] 每批查询数 2 -> 4（**只有 half 链**）=====
                const uint32_t d2cap = hfastRun ? (4u * NBu) : (2u * NBu);
                const uint32_t tbc = (uint32_t)(d2cap / al);
                const uint32_t tbCap = (hfastRun && ((al & 255u) == 0u)) ? 4u : 2u;
                const uint32_t tbMax = (tbc < 1u) ? 1u : ((tbc < tbCap) ? tbc : tbCap);""",
    "v2073_tbmax",
)

# --- Patch 2: v2072-t11-combo (Stage 5 equal-query-count 40-core partition) ---
src = replace_once(
    src,
    """    const int32_t S = (DD == 2) ? gxy : (gx * gy * gz);
    const int32_t cB = S * (int32_t)a.bid / 40, cE = S * (int32_t)(a.bid + 1) / 40;""",
    """    const int32_t S = (DD == 2) ? gxy : (gx * gy * gz);
    // ===== [v2072 · L2] 40 核按查询数均衡分区 =====
    const int32_t Q0i = (int32_t)((int64_t)m * (int64_t)a.bid / (int64_t)a.bn);
    const int32_t Q1i = (int32_t)((int64_t)m * (int64_t)(a.bid + 1) / (int64_t)a.bn);
    int32_t cB = 0, cE = 0;
    {
        int32_t lo = 0, hi = S;
        while (lo < hi) {
            const int32_t mid = (lo + hi) >> 1;
            if (u.qOff.GetValue((uint32_t)(mid + 1)) > Q0i) { hi = mid; } else { lo = mid + 1; }
        }
        cB = lo;
        lo = 0; hi = S;
        while (lo < hi) {
            const int32_t mid = (lo + hi) >> 1;
            if (u.qOff.GetValue((uint32_t)mid) >= Q1i) { hi = mid; } else { lo = mid + 1; }
        }
        cE = lo;
    }""",
    "v2072_partition_bounds",
)

src = replace_once(
    src,
    """    for (int32_t c = cB; c < cE; ++c) {
        const int32_t qn = u.qOff.GetValue((uint32_t)(c + 1)) - u.qOff.GetValue((uint32_t)c);
        if (qn <= 0) { continue; }""",
    """    for (int32_t c = cB; c < cE; ++c) {
        const int32_t cLo = (int32_t)u.qOff.GetValue((uint32_t)c);
        const int32_t cHi = (int32_t)u.qOff.GetValue((uint32_t)(c + 1));
        const int32_t qLo = (cLo > Q0i) ? cLo : Q0i;
        const int32_t qHi = (cHi < Q1i) ? cHi : Q1i;
        const int32_t qn  = qHi - qLo;
        if (qn <= 0) { continue; }
#ifdef RADIUS_PROBE
        RadiusProbeHook(11, qn);
#endif""",
    "v2072_cell_qlo_qhi",
)

old_qbase = "                const int32_t qbase = u.qOff.GetValue((uint32_t)c) + qp;"
new_qbase = "                const int32_t qbase = qLo + qp;"
cnt_qb = src.count(old_qbase)
if cnt_qb != 4:
    raise RuntimeError(f"Expected 4 occurrences of qbase in Stage 5, got {cnt_qb}")
src = src.replace(old_qbase, new_qbase)
print(f"Applied v2072_qbase (4 occurrences): OK")

# Write LF-only
out_kernel = P_OUT / "op_kernel/radius.cpp"
with open(out_kernel, "w", encoding="utf-8", newline="\n") as fp:
    fp.write(src)

# Verify CRLF == 0 and total size < 399360
total_bytes = 0
for f in FILES:
    raw = (P_OUT / f).read_bytes()
    crlf = raw.count(b"\r\n")
    assert crlf == 0, f"CRLF detected in {f}: {crlf}"
    total_bytes += len(raw)
    print(f"  {f:32s} {len(raw):7d} B  md5={hashlib.md5(raw).hexdigest()[:12]}  CRLF={crlf}")
print(f"TOTAL 4-file size = {total_bytes} B (budget 399360, margin {399360 - total_bytes} B)")
assert total_bytes < 399360
