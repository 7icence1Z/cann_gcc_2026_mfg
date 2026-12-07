# -*- coding: utf-8 -*-
"""Targeted combined verification for ops/radius/v2110-combo-us4-c6-runmerge:
  1) US4 thin path (D=3 mask + Tb=8 + by>1 guard) via build/v2107_verify/harness.py
  2) 40-thread true-sync CSR path (c6 kS n=640/4096, c5 D=3 runmerge+firstk, c4 D=2 halo, c3 f16)
"""
import os
import pathlib
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg")
PKG = "v2110-combo-us4-c6-runmerge"
KERNEL = ROOT / "ops" / "radius" / PKG / "op_kernel" / "radius.cpp"
OUTD = ROOT / "build" / "v2110_verify_out"
OUTD.mkdir(parents=True, exist_ok=True)

# === Part 1: US4 thin path ===
print("=== PART 1: US4 THIN PATH (v2107 levers A+B) ===")
sys.path.insert(0, str(ROOT / "build" / "v2107_verify"))
import harness as H

h = H.H(kernel=str(KERNEL), tag="v2110")
US4_CASES = [
    ("c1-d3-k32-f32", dict(n=448, m=75, d=3, k=32, r=6.0)),
    ("c7-d3-k32-f16", dict(n=448, m=75, d=3, k=32, r=6.0, dtype="f16")),
    ("c1-d3-k64-ign", dict(n=448, m=448, d=3, k=64, r=6.0, ign=True, same=True)),
    ("d2-k32-f32",    dict(n=448, m=75, d=2, k=32, r=6.0)),
]
bad_us4 = 0
for name, kw in US4_CASES:
    c = H.case_of(name, kw["n"], kw["m"], kw["d"], kw["k"], **{k: v for k, v in kw.items() if k not in ("n", "m", "d", "k")})
    t, e, s = h.run(c, 40)
    g = H.golden(c)
    bad, first = H.cmp_tokens(t, g)
    su = s["sum"] or {}
    bad_us4 += (bad != 0)
    print(f"  {name:16s} cmp={bad} ok={su.get('ok')}/{su.get('nq')} {su}")
    if bad != 0:
        print("   ERR:", e.strip().splitlines()[-1][:160])
if bad_us4:
    raise SystemExit(f"US4 FAIL ({bad_us4})")
print("PART 1 PASS")

# === Part 2: 40-thread true-sync CSR (v2108 kS + v2106 runmerge/firstk + c3/c4/c5) ===
print("\n=== PART 2: 40-THREAD TRUE-SYNC CSR (c6 kS + c5 D3 runmerge/firstk + c4/c3) ===")
src = (ROOT / "build" / "v2108_verify" / "_run_v2108_child.py").read_text(encoding="utf-8")
src = src.replace("PKG = 'v2108-c6-csr-unlock'", f"PKG = '{PKG}'")
src = src.replace(r"OUTD = r'D:\cann_gcc_2026_mfg\build\v2108_verify\_out'", f"OUTD = r'{OUTD}'")
lines = src.splitlines()
out_lines = []
in_cases = False
for ln in lines:
    if ln.startswith("CASES = ["):
        in_cases = True
        out_lines.append("""CASES = [
    ('c6-n640-k8',    640,  1024, 2,  8, 0.2500, 0, 0, 0, 0, 1, 32, 1024, 26),
    ('c6-n4k-k16',   4096,  4096, 2, 16, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 103),
    ('c6-n4k-k24',   4096,  4096, 2, 24, 0.1260, 0, 0, 0, 0, 1, 32, 1024, 103),
    ('c5-d3-sparse', 8192,  2048, 3, 64, 0.1800, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c5-d3-dense',  4096,  1024, 3, 64, 0.4000, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c4-d2-k64',    8192,  2048, 2, 64, 0.1500, 0, 0, 0, 0, 1, 0, 0, 0),
    ('c3-f16-k32',   4096,  1024, 2, 32, 0.1500, 1, 0, 0, 0, 1, 0, 0, 0),
]""")
        continue
    if in_cases:
        if ln.strip() == "]":
            in_cases = False
        continue
    out_lines.append(ln)
child_py = OUTD / "_run_v2110_child.py"
child_py.write_text("\n".join(out_lines), encoding="utf-8", newline="\n")
p = subprocess.run([sys.executable, "-X", "utf8", "-B", str(child_py)], capture_output=True, text=True, encoding="utf-8")
print(p.stdout)
if p.stderr:
    print("STDERR:", p.stderr[-1000:])
if p.returncode != 0:
    raise SystemExit(f"PART 2 EXIT {p.returncode}")
