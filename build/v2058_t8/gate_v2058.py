#!/usr/bin/env python3
"""40-thread full gate for v2058-t8-halo2d-ycast (halo2d 16 + c3 fp16 18 + us4 69)."""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUT = ROOT / "build/v2058_t8"
OUT.mkdir(parents=True, exist_ok=True)
PKG = "v2058-t8-halo2d-ycast"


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
        ROOT / "build/v2056_gate/test_v2056.py",
        [("PKG = 'v2056-csr-halo2d'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_out')",
          "OUTD = os.path.join(ROOT, 'build', 'v2058_t8', '_halo40')")],
        "halo2d",
    )
    run_patched(
        ROOT / "build/v2047_c3/test_c3_fp16.py",
        [("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % PKG),
         ("OUTD = os.path.join(HERE, '_c3fp16')",
          "OUTD = os.path.join(ROOT, 'build', 'v2058_t8', '_c3fp16')")],
        "c3_fp16",
    )
    print("\n================ us4_69 (%s) ================" % PKG, flush=True)
    r = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", "build/v2035_us4_body/suite_us4_sort.py", PKG],
        cwd=str(ROOT),
    )
    if r.returncode != 0:
        sys.exit(r.returncode)
    print("\nALL 3 GATES PASSED ON %s!" % PKG, flush=True)


if __name__ == "__main__":
    main()
