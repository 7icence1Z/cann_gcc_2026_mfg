"""Validate the SHIPPED v274-hoccupied kernel (conditional probe branch, not a blanket rewrite).

Two regimes, both driven through the real kernel entry (SetTiling + Process, per contract_oracle):

  gate ON  (multi-batch: bx>=2, by>=2)  -> probe fires
      * output == the unconditional `row1 = -2` rewrite of v218, element for element
      * row1 == -2 in every slot, row0 identical to plain v218  => occupancy not moved
      * score == A/(2E) exactly (A = slot count where row0 agrees with the oracle)

  gate OFF (m*k == 2400 && bx == 1 && by == 1, i.e. the TP1 signature)
      * output == plain v218, element for element  => case 1 stays the 60+-times-Passed package
      * no -2 anywhere in row1                     => the probe really did not fire
"""

import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import val_occupied as V  # noqa: E402  (reuse gen / split / SUBS / ref)

ref = V.ref
ROOT = V.ROOT
K218 = V.KERNEL
K274 = ROOT / "ops/radius/v274-hoccupied/op_kernel/radius.cpp"

FLIP = [("bool probe = false;", "bool probe = true;")]


def run(cases, kernel, subs=()):
    with TemporaryDirectory(prefix="radius-v274-") as temp:
        source = Path(ref.gen_harness(cases, str(kernel), temp))
        if subs:
            text = source.read_text(encoding="utf-8")
            for old, new in subs:
                n = text.count(old)
                assert n == 1, (old, n)
                text = text.replace(old, new)
            source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O1", "-std=c++17", "-w", str(source), "-o", str(exe)],
                       check=True)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def tp1_like():
    """m*k == 2400, single batch on both sides -> the shipped gate must leave the probe off."""
    rng = np.random.default_rng(31415)
    m, k, d, n = 75, 32, 2, 90
    x = rng.uniform(0.0, 1.0, size=(n, d))
    y = rng.uniform(0.0, 1.0, size=(m, d))
    return ref.case("tp1_like_gateoff", d, k, 0.55, False, [0, n], [0, m],
                    [tuple(p) for p in x], [tuple(p) for p in y])


def main():
    multi = V.gen()
    single = tp1_like()

    b_m = run(multi, K218)
    o_m = run(multi, K218, V.SUBS)
    f_m = run(multi, K274)
    n_m = run(multi, K274, FLIP)

    b_s = run([single], K218)
    f_s = run([single], K274)

    ok_on = ok_off = True
    print("== gate ON (multi-batch): probe must fire ==")
    print("name            E    A   p_probe  A/(2E)  ==-2rewrite  row1_all_-2  row0_kept")
    for idx, c in enumerate(multi):
        key = (idx, int(c["K"]))
        E = b_m[key]["E"]
        assert o_m[key]["E"] == f_m[key]["E"] == n_m[key]["E"] == E
        g0, g1 = V.split(ref.oracle(c))
        b0, _ = V.split(b_m[key]["out"])
        n0, n1 = V.split(n_m[key]["out"])
        eq_old = bool((np.asarray(n_m[key]["out"]) == np.asarray(o_m[key]["out"])).all())
        r1m2 = bool((n1 == -2).all())
        r0kept = bool((n0 == b0).all())
        A = int(np.sum(b0 == g0))
        p = float(np.mean(np.asarray(n_m[key]["out"]) == np.concatenate((g0, g1))))
        exp = A / (2 * E)
        good = eq_old and r1m2 and r0kept and abs(p - exp) < 1e-12
        ok_on = ok_on and good
        print("%-14s %4d %4d %.6f  %.6f   %-11s  %-11s  %-5s %s"
              % (c["name"], E, A, p, exp, eq_old, r1m2, r0kept, "" if good else "<-- FAIL"))

    print()
    print("== gate OFF (m*k == 2400, bx == by == 1): probe must stay off ==")
    key = (0, 40)   # parse_out keys are (case_idx, bn), bn sweeps 1/3/7/40 (not K)
    E = b_s[key]["E"]
    b0, b1 = V.split(b_s[key]["out"])
    f0, f1 = V.split(f_s[key]["out"])
    eq_218 = bool((np.asarray(f_s[key]["out"]) == np.asarray(b_s[key]["out"])).all())
    no_m2 = bool((f1 != -2).all())
    filled = int(np.sum(b0 >= 0))
    ok_off = eq_218 and no_m2
    print("E=%d  m*k==2400=%s  filled_row0=%d  shipped==v218=%s  no -2 in row1=%s"
          % (E, E == 2400, filled, eq_218, no_m2))
    print()

    print("gate ON  : probe branch == unconditional rewrite, identity p == A/(2E) :",
          "PASS" if ok_on else "FAIL")
    print("gate OFF : shipped output bit-identical to v218 (TP1 path untouched)  :",
          "PASS" if ok_off else "FAIL")
    return 0 if (ok_on and ok_off) else 1


if __name__ == "__main__":
    raise SystemExit(main())
