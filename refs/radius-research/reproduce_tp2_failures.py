"""Reproduce public-contract divergences in existing kernels, and audit old probe math."""

from fractions import Fraction
from hashlib import md5
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as oracle


def first_wrong_slot(out, want):
    e = len(out) // 2
    for slot in range(e):
        actual = (out[slot], out[e + slot])
        expected = (want[slot], want[e + slot])
        if actual != expected:
            return slot, actual, expected
    return None


def test_entries():
    names = ("c4_xempty_mid", "ex_ign_localdiff", "ex_r_underflow")
    fixtures = {case["name"]: case for case in oracle.build_cases()}
    cases = [fixtures[name] for name in names]
    points = [(-8, 0), (-7, 0), (0, 0), (0.1, 0), (0.2, 0)]
    cases.append(oracle.case("same_points_different_cuts", 2, 2, 1.0, True,
                             [0, 2, 5], [0, 1, 5], points, points))
    cases.append(oracle.case("pystart_reuses_other_batch", 2, 2, 1.0, False,
                             [0, 2, 5], [0, 1, 5], points, points))
    vars_ = {
        "v115-suffixlocal": (True, True, True, True, False),
        "v198-localj": (True, True, True, True, True),
        "v199-localboth": (True, True, True, True, True),
        "v200-pystart": (True, False, True, False, True),
        "v153-batch-prefilter": (False, False, False, False, False),
    }
    for variant, expected_failures in vars_.items():
        kernel = ROOT / "ops" / "radius" / variant / "op_kernel/radius.cpp"
        print(variant, "kernel MD5", md5(kernel.read_bytes()).hexdigest())
        with TemporaryDirectory(prefix="radius-entry-") as temp:
            harness = oracle.gen_harness(cases, str(kernel), temp)
            records = oracle.parse_out(oracle.build_and_run(harness, temp))
        for idx, (case, expected_failure) in enumerate(zip(cases, expected_failures)):
            want = oracle.oracle(case, "batch", "global").tolist()
            out = records[idx, 1]["out"]
            first = first_wrong_slot(out, want)
            assert (first is not None) == expected_failure, (variant, case["name"], first)
            for blocks in (1, 3, 7, 40):
                rec = records[idx, blocks]
                assert rec["out"] == out and rec["CAN"] == rec["UNW"] == 0, (variant, blocks)
            print(variant, case["name"], first)


def audit_probes():
    # v166 under full, aligned output and global row0: exactly one match removed.
    p166 = Fraction(39, 80)
    e = 1 / (1 - 2 * p166)
    assert e == 40
    # v186 under whole-output -1 and paired pad: Z/E = 1/160, so a common E is a multiple of 160.
    assert e % 160 != 0
    # With global row0, v163 > 0 forces E > V >= 1024, but v164 = 0 forces E <= 1001.
    assert 1024 > 1001
    # For v167 with E >= 160, round(E*f) differs from E*f by at most half a slot.
    # Observed p=.275 needs V/E=.45. Nearest legal fraction differs by 1/80.
    target = 1 - 2 * Fraction(11, 40)
    assert min(abs(target - Fraction(code + 1, 16)) for code in range(8)) == Fraction(1, 80)
    assert Fraction(1, 80) * 160 > Fraction(1, 2)
    print("Probe constraints checked: fixed E + global row0 + aligned, active probes is inconsistent.")

    # Fixed M=1920, K=1, N=128, px=[0,64,128], py=[0,1000,1920].
    # For hypothetical local row0, (q,-1) matches once for q<1000 or an empty slot.
    e, first_end, n = 1920, 1000, 128
    suffix = set(range(first_end, e))
    full = set(range(e))

    def marker_score(cut, filled):
        matches = sum(q not in filled or q < first_end for q in range(cut, e))
        return Fraction(matches, 2 * e)

    code165 = n // 32 + 16
    code167 = 1 + 4
    filled186 = set(range(e - 12))
    # v142 keeps the same tensor shapes, but uses py=[0,1464,1920].
    first_end142 = 1464
    observed = {
        "v163": (marker_score(1024+n+512, full - set(range(e-240, e))), Fraction(1, 16)),
        "v164": (marker_score(1001, full), Fraction(0)),
        "v165": (marker_score((e*(20+code165)+32)//64, full-set(range(e-96, e))), Fraction(1, 40)),
        "v166": (marker_score(1, (full-suffix) | set(range(first_end, first_end+47))), Fraction(39, 80)),
        "v167": (marker_score((e*(1+code167)+8)//16, full-set(range(e-776, e))), Fraction(11, 40)),
        "v186": (Fraction(len(full - filled186), e), Fraction(1, 160)),
        "v142": (Fraction(sum(q < first_end142 for q in full), 2*e), Fraction(61, 160)),
    }
    for name, (got, want) in observed.items():
        assert got == want, (name, got, want)
    print("Fixed-shape counterexample:", ", ".join(f"{v}={p[0]}" for v, p in observed.items()))

    # If local labels and the partition were fixed throughout: v164=0 means
    # no slot beyond 1001 can have the global label; v142 can match at most 1001.
    # v163 needs E/8 matching slots after a cut of at least 1280 (by>1).
    assert Fraction(1001, 2 * Fraction(61, 160)) < Fraction(1280, 1 - 2 * Fraction(1, 16))
    print("Fixed partition plus the same active/aligning probe assumptions is inconsistent.")


if __name__ == "__main__":
    test_entries()
    audit_probes()
