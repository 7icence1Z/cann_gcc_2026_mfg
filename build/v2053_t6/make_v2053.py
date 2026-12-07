#!/usr/bin/env python3
"""Build ops/radius/v2053-t6-combo by cleanly merging 3 disjoint hunks onto v2045-csr-v4:
  1. v2047-c3-fp16   (c3 FP16 coarse superset + exact verify in RadiusTile4Scan<2,true>)
  2. v2052-c6-tmpl   (c6 rowI constant template + redundant barrier removal in RadiusUbDirect)
  3. v2051-csr-top12 (c4/c5 CSR P5/P6 V_S batching + TOP-2 qn<8 96-lane per-query sort)
"""
import difflib
import hashlib
import pathlib
import shutil

ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE = ROOT / "ops/radius/v2045-csr-v4"
OUT  = ROOT / "ops/radius/v2053-t6-combo"
PKGS = [
    ("v2047-c3-fp16",   ROOT / "ops/radius/v2047-c3-fp16"),
    ("v2052-c6-tmpl",   ROOT / "ops/radius/v2052-c6-tmpl"),
    ("v2051-csr-top12", ROOT / "ops/radius/v2051-csr-top12"),
]

def md5(p: pathlib.Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest().upper()

def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(BASE, OUT)

    # Verify non-kernel files are identical across all 3 packages and base
    for rel in ["op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
        bm = md5(BASE / rel)
        for name, p in PKGS:
            assert md5(p / rel) == bm, f"{name} modified {rel}!"

    base_lines = (BASE / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines(keepends=True)

    # Collect hunks from each package against base
    all_hunks = []
    for name, p in PKGS:
        cur_lines = (p / "op_kernel/radius.cpp").read_text(encoding="utf-8").splitlines(keepends=True)
        sm = difflib.SequenceMatcher(None, base_lines, cur_lines, autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag != "equal":
                all_hunks.append((i1, i2, cur_lines[j1:j2], name, tag))

    # Sort by base start line and verify strictly disjoint
    all_hunks.sort(key=lambda x: (x[0], x[1]))
    for idx in range(1, len(all_hunks)):
        prev_end = all_hunks[idx - 1][1]
        cur_start = all_hunks[idx][0]
        assert prev_end <= cur_start, (
            f"Overlapping hunks: {all_hunks[idx-1][3]} [{all_hunks[idx-1][0]},{prev_end}) "
            f"vs {all_hunks[idx][3]} [{cur_start},{all_hunks[idx][1]})"
        )

    # Apply hunks to base_lines
    merged = []
    pos = 0
    for i1, i2, repl, name, tag in all_hunks:
        merged.extend(base_lines[pos:i1])
        merged.extend(repl)
        pos = i2
    merged.extend(base_lines[pos:])

    out_text = "".join(merged).replace("\r\n", "\n")
    out_kernel = OUT / "op_kernel/radius.cpp"
    with open(out_kernel, "w", encoding="utf-8", newline="\n") as f:
        f.write(out_text)

    # Write NOTES.md
    notes = """# v2053-t6-combo — T6 Disjoint 3-Front Combo (c3 FP16 + c6 rowI Template + c4/c5 CSR TOP-1/2)

- **Parent**: `ops/radius/v2045-csr-v4` (verified 8/8 Pass, 37.70, sid `6b0c72ff85ad43bbe004904e`)
- **Non-kernel files**: bit-identical to `v2045-csr-v4` (`workspace=0`).
- **Disjoint merged modules** (verified 0 overlapping hunks against `v2045-csr-v4`):
  1. `v2047-c3-fp16`: `RadiusTile4Scan<2, true>` FP16 coarse superset (`hR2Hi = half(r^2 * 1.02)`, `r2LoBits = bits(half(r^2 * 0.98))`) + FP32 exact verification (`RadiusBandHit<2>`) for `r in [0.01, 100.0]`. Targets c3 (`71.5 -> ~48 us`, `[UNVERIFIED]`).
  2. `v2052-c6-tmpl`: `RadiusUbDirect` constant `rowI` template (`tmpl`, 2048 B UB, `uEndT=185856 <= 192512`) replacing per-query `Duplicate(rowI)` + redundant end-of-batch `PIPE_ALL`. Targets c6 (`236 -> ~198 us`, `[UNVERIFIED]`).
  3. `v2051-csr-top12`: `RadiusGlobalCSR` TOP-1a (Stage 6 per-batch `V_S`), TOP-1b (Stage 5 `spOK` per-batch `V_S`), TOP-2 (`qn<8 && al64>=512 && !ignSame` 96-lane per-query `Sort32+MrgSort` with `nhx>96` fail-closed fallback). Zero extra UB (`DD=2: 188928 B`, `DD=3: 171520 B`). Targets c4 (`446 -> ~365 us`) and c5 (`202 -> ~120-165 us`, `[UNVERIFIED]`).
- **Pre-registered falsification**:
  - c3 >= 66 us -> FP16 chain did not yield expected speedup in Tile4Scan.
  - c6 >= 225 us -> per-query `Duplicate(rowI)` was hidden by pipeline.
  - c4 >= 425 us -> CSR P5/P6 `V_S` batching yielded <5%.
  - c5 >= 195 us -> c5 either did not hit `qsArm` (`qn<8`) or `nhx>96` fell back.
- **sid**: pending submission (T6).
"""
    with open(OUT / "NOTES.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(notes)

    tot = 0
    for rel in ["op_kernel/radius.cpp", "op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"]:
        fp = OUT / rel
        sz = fp.stat().st_size
        crlf = fp.read_bytes().count(b"\r\n")
        tot += sz
        print(f"  {rel:30s} {sz:7d} B  CRLF={crlf}  md5={md5(fp)}")
    print(f"  TOTAL: {tot} B (limit 399360 B, headroom {399360 - tot} B)")
    assert tot < 399360, f"Too large: {tot}"

if __name__ == "__main__":
    main()
