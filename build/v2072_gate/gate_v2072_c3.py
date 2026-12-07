#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""26-case 40-thread c3_fp16 gate for ops/radius/v2072-t11-combo.

Reuses the frozen `build/v2071_gate/gate_v2071_c3.py` as a module (read-only import) so the
case table (11 original + 8 true-c3 shapes + lattice/truncation cases), the `h16` relaxation
and the `C3POOL` probe print are byte-identical to the v2071 gate.  Only the package name and
the output directory are retargeted; the v2058 baseline dumps of the previous run are reused
for the bit-exact comparison (same fixtures, same seeds, same source package).

Usage: python -X utf8 -B build/v2072_gate/gate_v2072_c3.py
"""
import importlib.util
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = ROOT / "build" / "v2072_gate"
HERE.mkdir(parents=True, exist_ok=True)
PKG_NEW = "v2072-t11-combo"
PKG_BASE = "v2058-t8-halo2d-ycast"


def load():
    spec = importlib.util.spec_from_file_location(
        "g2071c3", str(ROOT / "build/v2071_gate/gate_v2071_c3.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.HERE = HERE
    m.PKG_NEW = PKG_NEW
    return m


def run_pkg(m, pkg, tag):
    import os
    text = m.SRC.read_text(encoding="utf-8")
    reps = [
        ("PKG = 'v2047-c3-fp16'", "PKG = '%s'" % pkg),
        ("OUTD = os.path.join(HERE, '_c3fp16')",
         "OUTD = os.path.join(ROOT, 'build', 'v2072_gate', '_out_%s')" % tag),
        (m.ANCHOR_CASE, m.ANCHOR_CASE + m.EXTRA_CASES),
        (m.OLD_PRINT, m.NEW_PRINT),
        (m.PROBE_ECHO_OLD, m.PROBE_ECHO_NEW),
    ]
    for old, new in reps:
        assert old in text, "anchor missing (%s): %r" % (pkg, old[:60])
        text = text.replace(old, new, 1)
    if pkg == PKG_NEW:
        text = m.relax_h16(text)
    dst = HERE / ("_run_%s.py" % tag)
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    env = dict(os.environ)
    env["C3DBG"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    print("\n================ c3_fp16  %s  (%s) ================" % (pkg, tag), flush=True)
    r = subprocess.run([sys.executable, "-X", "utf8", "-B", str(dst)] + list(sys.argv[1:]),
                       cwd=str(ROOT), env=env)
    return r.returncode


def compare_dumps():
    a = HERE / "_out_v2072"
    b = ROOT / "build" / "v2071_gate" / "_out_v2058"
    names = sorted(p.name for p in a.glob("_*.bin"))
    bad = []
    for nm in names:
        fa = a / nm
        fb = b / nm
        if not fb.exists():
            bad.append((nm, "基线缺该文件"))
            continue
        if fa.read_bytes() != fb.read_bytes():
            bad.append((nm, "字节不同"))
    print("\n-------- 与基线 %s 逐字节比对 --------" % PKG_BASE)
    print("  比对 %d 个 dump，不一致 %d 个" % (len(names), len(bad)))
    for nm, why in bad[:20]:
        print("   %-34s %s" % (nm, why))
    return bad


def main():
    m = load()
    rc1 = run_pkg(m, PKG_NEW, "v2072")
    bad = compare_dumps()
    if rc1 != 0:
        print("\nRESULT: FAIL  （%s 自身门禁未通过 rc=%d）" % (PKG_NEW, rc1))
        return 1
    if bad:
        print("\nRESULT: FAIL  （与基线不逐字节相同）")
        return 1
    print("\nRESULT: PASS  （v2072 A列==B列 逐字节 + 40/40 核 + 与 v2058 逐字节相同）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
