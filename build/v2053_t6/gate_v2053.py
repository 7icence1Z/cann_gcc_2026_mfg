#!/usr/bin/env python3
"""Run all 3 40-thread verification suites directly against ops/radius/v2053-t6-combo."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2053_t6"

def run_patched(src_script: pathlib.Path, replacements: list[tuple[str, str]], label: str):
    text = src_script.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in text, f"Anchor not found in {src_script}: {old}"
        text = text.replace(old, new, 1)
    dst = OUT / f"_run_{label}.py"
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"\n================ {label} (v2053-t6-combo) ================", flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)], cwd=str(ROOT))
    if r.returncode != 0:
        print(f"FAILED: {label} (rc={r.returncode})", flush=True)
        sys.exit(r.returncode)

def main():
    # 1. c3 FP16 40-thread gate
    run_patched(
        ROOT / "build/v2047_c3/test_c3_fp16.py",
        [
            ("PKG = 'v2047-c3-fp16'", "PKG = 'v2053-t6-combo'"),
            ("OUTD = os.path.join(HERE, '_c3fp16')", "OUTD = os.path.join(ROOT, 'build', 'v2053_t6', '_c3fp16')"),
        ],
        "c3_fp16",
    )
    # 2. c6 rowI template 40-thread gate
    run_patched(
        ROOT / "build/v2052_c6/test_v2052.py",
        [
            ("PKG_NEW = 'v2052-c6-tmpl'", "PKG_NEW = 'v2053-t6-combo'"),
            ("OUTD = os.path.join(HERE, '_out')", "OUTD = os.path.join(ROOT, 'build', 'v2053_t6', '_c6tmpl')"),
        ],
        "c6_tmpl",
    )
    # 3. CSR TOP-1/TOP-2 40-thread gate
    run_patched(
        ROOT / "build/v2051_csr/test_v2051.py",
        [
            ("PKG = 'v2051-csr-top12'", "PKG = 'v2053-t6-combo'"),
            ("OUTD = os.path.join(HERE, '_csr40')", "OUTD = os.path.join(ROOT, 'build', 'v2053_t6', '_csrtop12')"),
        ],
        "csr_top12",
    )
    print("\nALL 3 40-THREAD GATES PASSED ON v2053-t6-combo!", flush=True)

if __name__ == "__main__":
    main()
