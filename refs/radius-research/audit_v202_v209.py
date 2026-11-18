"""Audit existing Radius bundles through the kernel entry and check probe counterexamples."""

from fractions import Fraction
from hashlib import md5
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as oracle


def run_entries():
    def case(name, x, y, px, py, r=1):
        return oracle.case(name, 2, 1, r, False, px, py,
                           [(v, 0) for v in x], [(v, 0) for v in y])

    fixtures = [
        case("x_split_keeps_hit", [0, 4], [0], [0, 1, 2], [0, 1]),
        case("x_split_removes_hit", [4, 0], [0], [0, 1, 2], [0, 1]),
        case("y_split_orphan", [0], [0, 0], [0, 1], [0, 1, 2]),
        case("uneven_y", [0, 4], [0, 4, 4, 4, 4], [0, 1, 2], [0, 1, 5]),
        case("underflow_single", [0], [0], [0, 1], [0, 1], r=1e-30),
    ]
    results = {}
    for number in (115, 151, 173, *range(202, 210)):
        variant = next((ROOT / "ops/radius").glob(f"v{number}-*"))
        kernel = variant / "op_kernel/radius.cpp"
        with TemporaryDirectory(prefix="radius-new-review-") as temp:
            path = oracle.gen_harness(fixtures, str(kernel), temp)
            records = oracle.parse_out(oracle.build_and_run(path, temp))
        output = {}
        for idx, fixture in enumerate(fixtures):
            original = records[idx, 1]
            assert original["CAN"] == original["UNW"] == 0
            assert all(records[idx, bn] == original for bn in (3, 7, 40))
            e = original["E"]
            output[fixture["name"]] = list(zip(original["out"][:e], original["out"][e:]))
        results[number] = output
        print(variant.name, md5(kernel.read_bytes()).hexdigest(), output)

    baseline = results[202]
    assert results[115]["x_split_removes_hit"] == [(0, 1)]
    assert results[151]["x_split_removes_hit"] == [(0, 1)]
    assert baseline["x_split_removes_hit"] == results[173]["x_split_removes_hit"] == [(-1, -1)]
    assert baseline["underflow_single"] == [(0, 0)] != results[115]["underflow_single"]
    assert baseline["y_split_orphan"] == [(0, 0), (1, 0)]
    assert results[173]["y_split_orphan"] == [(0, 0), (-1, -1)]
    assert baseline["uneven_y"] == results[151]["uneven_y"]
    assert baseline["uneven_y"][1] == (1, 1)
    assert results[203]["uneven_y"][1] == (-1, -1)
    assert results[205]["uneven_y"][1] == (1, 0)
    assert results[206]["uneven_y"][1] == (0, 0)
    assert results[207]["y_split_orphan"] == results[208]["y_split_orphan"]
    for number in (204, 207, 208, 209):
        assert baseline["x_split_keeps_hit"] == [(0, 0)] != results[number]["x_split_keeps_hit"]
        assert results[number]["underflow_single"] == baseline["underflow_single"]


def probe_bounds():
    e = 160
    golden = [(i, 0) for i in range(e - 1)] + [(-1, -1)]
    alternative = [(i, 0) for i in range(e)]
    row1_probe = [(-2, j) for _, j in alternative]

    def precision(got, want):
        return Fraction(sum(a == b for p, q in zip(got, want) for a, b in zip(p, q)), 2 * e)

    assert precision(row1_probe, golden) == Fraction(159, 320)
    assert precision(alternative, golden) == Fraction(159, 160)
    # Second batch starts at query 158, with a hit for i=158 and an empty i=159.
    local_row0 = golden[:158] + [(0, 0), (-1, -1)]
    o0_probe = [(i, -1) for i, _ in golden]
    assert precision(o0_probe, local_row0) == Fraction(1, 2)
    print("Counterexamples: row1 probe reaches maximum despite one excess hit;",
          "row0 probe reaches 0.5 with local labels.")


if __name__ == "__main__":
    run_entries()
    probe_bounds()
