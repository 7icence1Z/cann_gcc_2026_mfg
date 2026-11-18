"""Classify Radius failures on fixed inputs without altering any operator source."""

from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as oracle


def compare(actual, expected):
    actual = np.asarray(actual).reshape(2, -1)
    expected = np.asarray(expected).reshape(2, -1)
    assert actual.shape == expected.shape
    mismatches = np.count_nonzero(actual != expected, axis=1).tolist()
    return mismatches, Fraction(actual.size - sum(mismatches), actual.size)


def same_precision():
    a, b = np.array([0x3E7EB74D, 0x3F77F41F], dtype=np.uint32).view(np.float32)
    rounded_square = np.float32(b * b)
    separate = np.float32(a * a + rounded_square)
    fused = np.float32(float(a) * float(a) + float(rounded_square))
    assert separate == 1.0 and fused == np.nextafter(np.float32(1), np.float32(2))

    x = [(4, 0), (0, 0), (a, b), (0, 0)]
    case = oracle.case("collision", 2, 1, 1.0, False,
                       [0, 2, 4], [0, 4, 10], x, [(0, 0)] * 10)
    expected = oracle.oracle(case, "batch", "global").reshape(2, -1)
    assert expected[1].tolist() == [1] * 4 + [2] * 6
    local_y = expected.copy()
    local_y[0, 4:] -= 4
    local_x = expected.copy()
    local_x[1, 4:] -= 2
    fused_rows = expected.copy()
    fused_rows[1, 4:] = 3
    full_scan = oracle.oracle(case, "global", "global").reshape(2, -1)
    outcomes = dict(local_y=local_y, local_x=local_x, full_scan=full_scan, fused=fused_rows)
    assert len({data.tobytes() for data in outcomes.values()}) == len(outcomes)
    for name, actual in outcomes.items():
        wrong, precision = compare(actual, expected)
        assert (actual >= 0).all() and precision == Fraction(7, 10)
        print("same-precision", name, "row errors", wrong, "precision", precision)

    radius_json = 0.1
    host_r = np.float32(radius_json)
    host_r2 = np.float32(host_r * host_r)
    squared_before_cast = np.float32(radius_json * radius_json)
    assert host_r2 == np.nextafter(squared_before_cast, np.float32(np.inf))
    distances = np.array([host_r2, 0], dtype=np.float32)
    assert np.flatnonzero(distances <= host_r2)[0] == 0
    assert np.flatnonzero(distances <= squared_before_cast)[0] == 1
    print("radius threshold", hex(host_r2.view("uint32")), hex(squared_before_cast.view("uint32")))


def arithmetic_sampling():
    rng = np.random.default_rng(9118)
    n = 1 << 20
    xy = rng.uniform(-1, 1, (2, 2, n)).astype(np.float32)
    across_square = xy[0] - xy[1]
    horizontal = rng.uniform(0.05, 0.99, n).astype(np.float32)
    vertical = np.sqrt(1 - horizontal.astype(np.float64) ** 2).astype(np.float32)
    for name, (a, b) in (("independent", across_square), ("unit circle", (horizontal, vertical))):
        b2 = b * b
        separate = a * a + b2
        fused = (a.astype(np.float64) ** 2 + b2.astype(np.float64)).astype(np.float32)
        flips = np.count_nonzero((separate <= 1) != (fused <= 1))
        print("arithmetic-sampling", name, f"{flips}/{n}", "membership flips")


def width_injection():
    # Each query has ample in-batch candidates. Changing K in the emulated
    # tiling is the only variable; the allocated output keeps reference K=3.
    x = [(0, 0)] * 6 + [(10, 10)] * 6
    y = [(0, 0)] * 2 + [(10, 10)] * 2
    case = oracle.case("width", 2, 3, 1.0, False, [0, 6, 12], [0, 2, 4], x, y)
    expected = oracle.oracle(case, "batch", "global").reshape(2, -1)
    kernel = ROOT / "ops/radius/v115-suffixlocal/op_kernel/radius.cpp"
    infill = "td.k = (uint32_t)c.K;"
    for host_k in (3, 2, 4):
        with TemporaryDirectory(prefix="radius-width-") as temp:
            harness = Path(oracle.gen_harness([case], str(kernel), temp))
            source = harness.read_text(encoding="utf-8")
            assert source.count(infill) == 1
            harness.write_text(source.replace(infill, f"td.k = {host_k}u;"), encoding="utf-8")
            records = oracle.parse_out(oracle.build_and_run(str(harness), temp))
        normal = records[0, 1]
        for blocks in (3, 7, 40):
            assert records[0, blocks] == normal, (host_k, blocks)
        wrong, precision = compare(normal["out"], expected)
        assert (normal["CAN"], normal["UNW"]) == {3: (0, 0), 2: (0, 8), 4: (8, 0)}[host_k]
        assert (precision == 1) == (host_k == 3)
        print("width", host_k, "row errors", wrong, "precision", precision,
              "unwritten", normal["UNW"], "overrun", normal["CAN"])


def batch_isolation():
    # Changing a point in x batch 1 must leave y batch 0 unchanged.
    y = [(0, 0), (3, 3)]
    cases = [
        oracle.case(name, 2, 2, 1.0, False, [0, 1, 2], [0, 1, 2], x, y)
        for name, x in (("before", [(9, 9), (3, 3)]), ("after", [(9, 9), (0, 0)]))
    ]
    for variant, cutoff_leaks in (("v115-suffixlocal", True), ("v153-batch-prefilter", False)):
        kernel = ROOT / "ops" / "radius" / variant / "op_kernel/radius.cpp"
        with TemporaryDirectory(prefix="radius-batch-") as temp:
            harness = oracle.gen_harness(cases, str(kernel), temp)
            observed = oracle.parse_out(oracle.build_and_run(harness, temp))
        for blocks in (1, 3, 7, 40):
            earlier_query = [np.array(observed[i, blocks]["out"]).reshape(2, 4)[:, :2] for i in range(2)]
            assert (not np.array_equal(*earlier_query)) == cutoff_leaks
        print("batch-isolation", variant, [out.tolist() for out in earlier_query])


if __name__ == "__main__":
    same_precision()
    arithmetic_sampling()
    width_injection()
    batch_isolation()
