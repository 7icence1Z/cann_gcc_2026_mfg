import hashlib
import pathlib
import shutil

ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
BASE = ROOT / "ops/radius/v2032b-csr-sortpool-fix"
V2036 = ROOT / "ops/radius/v2036-c6-ubxband"
V2039 = ROOT / "ops/radius/v2039-c3-fast"
V2040 = ROOT / "ops/radius/v2040-us4-slim"
DST = ROOT / "ops/radius/v2042-combo-t2"

if DST.exists():
    shutil.rmtree(DST)
shutil.copytree(V2040, DST)

# Start from v2040 kernel (already has S1-S5 + v2035 Seg + 2 comment blocks trimmed)
k = (V2040 / "op_kernel/radius.cpp").read_text(encoding="utf-8")

# 1. Apply v2039-c3-fast hunks (RadiusTile4Scan)
old_2039_1 = """        //   d2b 32768 | ttb 32768 | sel 8192 | mk4 1088 | qy0/qy1/qct/qfl 各 128 |
        //   ⇒ ubEnd = 125 504；w0/w1 各 2048*8 = 16 384 ⇒ wEnd = 158 272 <= 188*1024"""
new_2039_1 = """        //   d2b 32768 | ttb 32768 | sel 32768 | mk4 1088 | qy0/qy1/qct/qfl 各 128 |
        //   ⇒ ubEnd = 150 080；w0/w1 各 2048*8 = 16 384 ⇒ wEnd = 182 848 <= 188*1024
        //   [v2039] `sel` 由 `NB` 扩到 `4*NB`（32768 B，+24 576 B）：每批 `na<=4` 条查询各占
        //   一个 `NB` 槽，一次 V→S 排干服务全批（原实现逐查询 `PipeBarrier<PIPE_ALL>`）。"""
assert k.count(old_2039_1) == 1
k = k.replace(old_2039_1, new_2039_1, 1)

old_2039_2 = "        const uint32_t oSEL  = cur; cur = ((cur + NBu * 4u + 63u) & ~63u);"
new_2039_2 = "        const uint32_t oSEL  = cur; cur = ((cur + 4u * NBu * 4u + 63u) & ~63u);"
assert k.count(old_2039_2) == 1
k = k.replace(old_2039_2, new_2039_2, 1)

old_2039_3 = "        LocalTensor<int32_t>  sel  (TPosition::VECCALC, oSEL, NBu);"
new_2039_3 = """        //   [v2039] `sel` 槽区按 `4*NB` 预留（见下 `oSEL`），每批第 t 条查询用第 t 个槽，
        //   槽句柄在抽取处按需构造（`selt` / `sel2`），此处不再整体声明。"""
assert k.count(old_2039_3) == 1
k = k.replace(old_2039_3, new_2039_3, 1)

old_2039_4 = """#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        const int64_t qi = cqs0 + qq;          // [v2007] 段内局部号 -> 全局查询号
                        const int64_t qrow = qi * kk;
                        uint32_t cntq0 = qct.GetValue((uint32_t)qq);
                        uint64_t selv = 0;
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        GatherMask(sel, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv);
                        PipeBarrier<PIPE_ALL>();
                        int64_t nh = (int64_t)selv;
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
                        auto sel2 = sel.ReinterpretCast<int64_t>();"""
new_2039_4 = """#ifdef V2007_C3AN_PROBE
                    ++g_v2007_batches;
#endif
                    // ---- [v2039] 批次化抽取：na<=4 条独立 GatherMask + 1 道 V_S ----
                    uint64_t selv4[4];
                    for (uint32_t t0 = 0; t0 < 4u; ++t0) { selv4[t0] = 0ull; }
                    for (uint32_t t = 0; t < na; ++t) {
                        LocalTensor<uint32_t> mkt(TPosition::VECCALC,
                            (uint32_t)(oMK4 + (uint32_t)((t * al) >> 3)), 1u);
                        LocalTensor<int32_t> selt(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), NBu);
                        GatherMask(selt, ix.ReinterpretCast<int32_t>(), mkt, true, nvu,
                                   {1, 1, 0, 0}, selv4[t]);
                        PipeBarrier<PIPE_V>();
                    }
                    SetFlag<HardEvent::V_S>(0);
                    WaitFlag<HardEvent::V_S>(0);
                    for (uint32_t t = 0; t < na; ++t) {
                        const int64_t qq = (int64_t)qi4[t];
                        const int64_t qi = cqs0 + qq;          // [v2007] 段内局部号 -> 全局查询号
                        const int64_t qrow = qi * kk;
                        uint32_t cntq0 = qct.GetValue((uint32_t)qq);
                        int64_t nh = (int64_t)selv4[t];
                        if (nh > NB) { nh = NB; }
                        int64_t cntq = (int64_t)cntq0;
                        LocalTensor<int64_t> sel2(TPosition::VECCALC,
                            (uint32_t)(oSEL + t * NBu * 4u), (uint32_t)(NBu >> 1));"""
assert k.count(old_2039_4) == 1
k = k.replace(old_2039_4, new_2039_4, 1)

# 2. Extract RadiusC6UbXBand + its dispatch from v2036-c6-ubxband (exact hunk lines from diff)
k2036 = (V2036 / "op_kernel/radius.cpp").read_text(encoding="utf-8")
k2036_lines = k2036.splitlines()
# In v2036, hunk 12 is ('insert', 3494, 3493, 3145, 3687) -> 0-based [3144:3687]
c6_block = "\n".join(k2036_lines[3144:3687]) + "\n"
assert "RadiusC6UbXBand" in c6_block, "c6_block missing RadiusC6UbXBand"
print("Extracted RadiusC6UbXBand block bytes:", len(c6_block))

b_lines = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines()
anchor_3494 = "\n".join(b_lines[3493:3497])
assert k.count(anchor_3494) == 1, f"anchor_3494 not found: {anchor_3494!r}"
k = k.replace(anchor_3494, c6_block + anchor_3494, 1)

# Insert v2036 dispatch in RadiusRunRange: hunk 14 is ('insert', 4096, 4095, 4268, 4271) -> 0-based [4267:4271]
disp_insert = "\n".join(k2036_lines[4267:4271]) + "\n"
assert "RadiusC6UbXBand" in disp_insert, f"disp_insert unexpected: {disp_insert!r}"
print("v2036 dispatch snippet:\n" + disp_insert)

anchor_4096 = "\n".join(b_lines[4095:4099])
assert k.count(anchor_4096) == 1, f"anchor_4096 not found: {anchor_4096!r}"
k = k.replace(anchor_4096, disp_insert + anchor_4096, 1)

# 3. Also apply v2036's pure-comment trims that don't overlap v2040 to keep total upload < 390 KB
v2036_comment_trims = [
    (563, 589),
    (745, 762),
    (816, 837),
    (1230, 1255),
    (1478, 1508),
    (1964, 1983),
    (2312, 2335),
    (3749, 3771),
]
for i1, i2 in v2036_comment_trims:
    chunk = "\n".join(b_lines[i1:i2]) + "\n"
    if all(l.strip() == "" or l.strip().startswith("//") for l in b_lines[i1:i2]):
        if k.count(chunk) == 1:
            k = k.replace(chunk, "", 1)

(DST / "op_kernel/radius.cpp").write_text(k, encoding="utf-8", newline="\n")

# Write NOTES.md
notes = """# v2042-combo-t2 (T2 Grand Combo: c6 UbXBand + c3 Tile4 Batch + us4/c2 Slim)

- **Parent**: `v2032b-csr-sortpool-fix` (sid `6b0c38fe85ad43bbe057f254`, 8/8 Pass, 37.89)
- **Merged Disjoint Fronts** (zero overlapping code hunks, `op_host/radius.cpp` & `tiling_key` & `radius_tiling.h` byte-identical to `v2032b`):
  1. **c6 (`v2036-c6-ubxband`)**: `RadiusC6UbXBand` — 1D x-bucket UB-CSR (`nb <= 32`, `CP + 64 <= 8640`, UB peak 180,864 B <= 188 KB), 64-lane aligned `CompareScalar`, merged 3-bucket contiguous scan + 3-way merge of bucket-local ascending `j`.
  2. **c3 (`v2039-c3-fast`)**: `RadiusTile4Scan` — expand `sel` to `4*NB`, issue `na <= 4` independent `GatherMask` ops followed by 1× `HardEvent::V_S` instead of per-query `PipeBarrier<PIPE_ALL>()`.
  3. **c1/c2/c7/c8 (`v2040-us4-slim` incl. `v2035`)**: `RadiusSmallDirectSeg` for multi-batch fp32 (`c2`) + `RadiusSmallDirect` S1–S5 slimming (−4 `PIPE_ALL`, `V_MTE3`/`MTE3_V` DMA overlap, 5× int64 div → 2× uint32 div + bitmask).
- **Status**: `[UNVERIFIED]` on judge until submitted at T2 (>= 01:23 +08:00).
- **Local Gates**: `_prefire_check`, `host_syntax_check`, `test_ubxband40.py`, `test_c3_bn40.py`, `suite_us4_sort.py`, `suite_seg_sort.py`, `suite_stub.py`.
"""
(DST / "NOTES.md").write_text(notes, encoding="utf-8", newline="\n")

files = [
    "op_kernel/radius_tiling.h",
    "op_kernel/tiling_key_radius.h",
    "op_host/radius.cpp",
    "op_kernel/radius.cpp",
]
total = 0
for f in files:
    b = (DST / f).read_bytes()
    total += len(b)
    print(f"  {f}: {len(b)} B, CRLF={b.count(b'\\r\\n')}, md5={hashlib.md5(b).hexdigest()[:12]}")
print(f"TOTAL upload bytes = {total} (limit 399360, margin = {399360 - total} B)")
assert total < 399360, "Exceeds 390 KB!"
