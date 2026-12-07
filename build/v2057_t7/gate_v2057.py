#!/usr/bin/env python3
"""40-thread full gate for v2057-t7-adw-ycast (c3 fp16 + c6 ADW 4-tier + CSR 24)."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build" / "v2057_t7"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2057-t7-adw-ycast"


def run_patched(src_script, replacements, label):
    text = src_script.read_text(encoding="utf-8")
    for old, new in replacements:
        assert old in text, "Anchor not found in %s: %s" % (src_script, old)
        text = text.replace(old, new, 1)
    dst = OUT / ("_run_%s.py" % label)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("\n================ %s (%s) ================" % (label, PKG), flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)], cwd=str(ROOT))
    if r.returncode != 0:
        print("FAILED: %s (rc=%d)" % (label, r.returncode), flush=True)
        sys.exit(r.returncode)


def main():
    run_patched(
        ROOT / "build/v2047_c3/test_c3_fp16.py",
        [("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_c3fp16')",
          "OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_c3fp16')")],
        "c3_fp16",
    )
    run_patched(
        ROOT / "build/v2055_gate/test_v2055.py",
        [("'v2055-c6-adw'", "'%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_out')",
          "OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_c6adw')"),
         ("GATE = os.path.join(HERE, '_run_v2055.py')",
          "GATE = os.path.join(ROOT, 'build', 'v2057_t7', '_run_v2057_c6.py')"),
         ("'build', 'v2055_gate', '_out'",
          "'build', 'v2057_t7', '_c6adw'")],
        "c6_adw",
    )
    run_patched(
        ROOT / "build/v2051_csr/test_v2051.py",
        [("PKG = 'v2051-csr-top12'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_csr40')",
          "OUTD = os.path.join(ROOT, 'build', 'v2057_t7', '_csr40')")],
        "csr40",
    )
    print("\nALL 3 40-THREAD GATES PASSED ON %s!" % PKG, flush=True)


if __name__ == "__main__":
    main()
