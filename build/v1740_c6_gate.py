# -*- coding: utf-8 -*-
"""c6 真实规模 bn=40 专项对拍与活性验证（n=5120/6000, m=43264, k=16, D=2, f32）。"""
import os, sys, tempfile
import numpy as np

sys.path.insert(0, "build")
import v1720_sparse_gate as sg


def make_c6_case(ab, n, m, k, r, side, ign=0, seed=1740):
    rng = np.random.default_rng(seed)
    x = rng.uniform(0.0, side, size=(n, 2)).astype(np.float32)
    y = rng.uniform(0.0, side, size=(m, 2)).astype(np.float32)
    if ign:
        y[:min(m, n):4] = x[:min(m, n):4]
    return ab.REF._mk_case(x, y, float(r), int(k), [0, n], [0, m], ignore_same=bool(ign), dtype="f32")


def main():
    pkg = sys.argv[1] if len(sys.argv) > 1 else "v1740-c6-cells"
    ref = sys.argv[2] if len(sys.argv) > 2 else "v940-c2vec"
    bn = int(sys.argv[3]) if len(sys.argv) > 3 else 40
    ab = sg.ab
    cases = [
        ("c6-n5120-m43264-k16-sparse", make_c6_case(ab, 5120, 43264, 16, 1.5, 50.0, 0, 17401)),
        ("c6-n5120-m43264-k16-dense",  make_c6_case(ab, 5120, 43264, 16, 3.5, 50.0, 0, 17402)),
        ("c6-n6000-m43264-k16-ign",    make_c6_case(ab, 6000, 43264, 16, 2.5, 50.0, 1, 17403)),
    ]
    with tempfile.TemporaryDirectory(prefix="v1740c6_") as td:
        ab.CASE = os.path.join(td, "_case.txt")
        ex_pkg, _ = sg.compose(pkg, True, "pkgB", td, probe=True)
        ex_ref, _ = sg.compose(ref, True, "refB", td, probe=False)
        bad = 0
        for name, c in cases:
            o1 = os.path.join(td, name + "_pkg.bin")
            o2 = os.path.join(td, name + "_ref.bin")
            r1, e1 = ab.run(ex_pkg, c, o1, bn)
            r2, e2 = ab.run(ex_ref, c, o2, bn)
            b1 = open(o1, "rb").read()
            b2 = open(o2, "rb").read()
            ok = (b1 == b2 and len(b1) > 0)
            if not ok:
                bad += 1
            sg_line = ""
            for ln in (e1 or "").splitlines():
                if "[SG]" in ln:
                    sg_line = ln.strip()
            print(f"  {name:28s}  {'PASS' if ok else 'FAIL'}  bytes={len(b1)}  {sg_line}")
        print(f"\nRESULT: {'PASS' if bad == 0 else 'FAIL'} ({bad} 不一致 / 共 {len(cases)})")
        return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
