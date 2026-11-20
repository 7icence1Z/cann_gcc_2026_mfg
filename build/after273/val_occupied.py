"""Calibrate the H_occupied probe: row0 faithful + row1 == -2 everywhere  =>  p == A/(2E).

Why: the 88-shot ledger keeps failing to separate "wrong occupancy" from "wrong row1".
A package that writes row0 exactly as now (i on hits, -1 on empty) but row1 = -2 in every
slot can only match golden's row0, so its score IS the occupancy-agreement fraction A/E.
This script proves that identity on the real kernel entry (v218 base, temp copy) for
synthetic multi-batch cases, and also reports the plain base for comparison.
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as ref

KERNEL = ROOT / "ops/radius/v218-wrapscan/op_kernel/radius.cpp"

SUBS = [
    ("o1[slot + cnt] = j + 0;", "o1[slot + cnt] = -2;"),
    ("o1[slot + cnt] = j + 1;", "o1[slot + cnt] = -2;"),
    ("o1[slot + cnt] = j + 2;", "o1[slot + cnt] = -2;"),
    ("o1[slot + cnt] = j + 3;", "o1[slot + cnt] = -2;"),
    ("o1[slot + cnt] = j;", "o1[slot + cnt] = -2;"),
    ("o1[slot + c] = -1;", "o1[slot + c] = -2;"),
]


def run(cases, kill_row1=False):
    with TemporaryDirectory(prefix="radius-occ-") as temp:
        source = Path(ref.gen_harness(cases, str(KERNEL), temp))
        if kill_row1:
            text = source.read_text(encoding="utf-8")
            for old, new in SUBS:
                n = text.count(old)
                assert n == 1, (old, n)
                text = text.replace(old, new)
            source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def gen():
    rng = np.random.default_rng(2718)
    out = []
    # (d, m, k, r, n, bx, by) - all multi-batch on both sides.
    for name, d, m, k, r, n, bx, by in [
        ("occ_2x2", 3, 20, 3, 0.55, 40, 2, 2),
        ("occ_3x3", 3, 21, 7, 0.55, 42, 3, 3),
        ("occ_2x3", 2, 18, 3, 0.70, 36, 2, 3),
        ("occ_3x2", 3, 24, 7, 0.45, 48, 3, 2),
        ("occ_2x2_tight", 2, 16, 1, 0.30, 32, 2, 2),
        ("occ_sparse_3d", 3, 24, 3, 0.25, 40, 2, 2),
        ("occ_sparse_3d7", 3, 28, 7, 0.35, 44, 3, 3),
    ]:
        x = rng.uniform(0.0, 1.0, size=(n, d))
        y = rng.uniform(0.0, 1.0, size=(m, d))
        px = [int(round(n * b / bx)) for b in range(bx + 1)]
        py = [int(round(m * b / by)) for b in range(by + 1)]
        out.append(ref.case(name, d, k, r, False, px, py,
                            [tuple(p) for p in x], [tuple(p) for p in y]))
    return out


def split(out):
    """flat 2E list -> (row0, row1) int64 arrays."""
    a = np.asarray(out, dtype=np.int64).reshape(-1)
    assert a.shape[0] % 2 == 0, a.shape
    E = a.shape[0] // 2
    return a[:E], a[E:]


def main():
    cases = gen()
    base = run(cases)
    probe = run(cases, kill_row1=True)
    rows = []
    ok = True
    for idx, c in enumerate(cases):
        key = (idx, int(c["K"]))
        b_out = base[key]["out"]
        p_out = probe[key]["out"]
        assert base[key]["E"] == probe[key]["E"] == int(c["K"]) * len(c["y"])
        E = base[key]["E"]
        g0, g1 = split(ref.oracle(c))
        b0, b1 = split(b_out)
        p0, p1 = split(p_out)
        A = int(np.sum(b0 == g0))          # occupancy agreement (row0 equal)
        B = int(np.sum(b1 == g1))          # row1 equal, on the plain base
        p_base = (A + B) / (2 * E)
        p_probe = float(np.mean(np.concatenate((p0, p1)) == np.concatenate((g0, g1))))
        exp_probe = A / (2 * E)
        base_same_occ = int(np.sum(p0 == b0))   # probe must not move occupancy
        rows.append((c["name"], E, A, B, p_base, p_probe, exp_probe, base_same_occ))
        if abs(p_probe - exp_probe) > 1e-12:
            ok = False
        if base_same_occ != E:
            ok = False
    print("name            E     A    B   p_base   p_probe   A/(2E)  occ_kept")
    for r in rows:
        print("%-14s %4d %4d %4d  %.6f  %.6f  %.6f  %s"
              % (r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7] == r[1]))
    print()
    print("identity  p_probe == A/(2E)  :", "PASS" if ok else "FAIL")
    print("probe keeps occupancy       :", "PASS" if ok else "FAIL")
    print("ceiling = A/E = 2*p_probe   :",
          "  ".join("%s->%.4f" % (r[0], 2 * r[5]) for r in rows))
    print("plain base A/E (same ceiling):",
          "  ".join("%s->%.4f" % (r[0], r[2] / r[1]) for r in rows))
    print("plain base B == A on every case:",
          all(r[3] == r[2] for r in rows),
          "(=> on this base the score is occupancy-limited, row1 never adds beyond it)")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
