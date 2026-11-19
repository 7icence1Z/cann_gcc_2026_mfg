"""Exercise v295/v296 with independent synthetic pointer and tiling faults."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as ref

ENTRY = "radius<float>(xp, yp, (GM_ADDR)c.px, (GM_ADDR)c.py, (GM_ADDR)o, nullptr, (GM_ADDR)&td);"
INJECTIONS = [
    "",                             # Valid descriptors and CSR offsets.
    "px[c.bx] -= 1;",               # Same allocation, corrupted x-tail value.
    "py[c.by] -= 1;",               # Same allocation, corrupted y-tail value.
    "td.n -= 1; td.m -= 1;",        # Metadata wrong, actual arrays and output size unchanged.
    "px.swap(py);",                 # N != M, but Bx == By, so both reads stay in bounds.
]
POINTS = [(16 * i, 0) for i in range(4)]
CASE = ref.case("tail_fixture", 2, 3, 1, False, [0, 6, 12], [0, 2, 4],
                [p for p in POINTS for _ in range(3)], POINTS)


def run(package):
    kernel = ROOT / "ops/radius" / package / "op_kernel/radius.cpp"
    with TemporaryDirectory(prefix="radius-tail-") as temp:
        source = Path(ref.gen_harness([CASE] * len(INJECTIONS), str(kernel), temp))
        code = source.read_text(encoding="utf-8")
        assert code.count(ENTRY) == 1
        before = "std::vector<int64_t> px(c.px, c.px+c.bx+1), py(c.py, c.py+c.by+1);"
        switch = "switch(c.id) {" + "".join(
            f"case {i}: {injection} break;" for i, injection in enumerate(INJECTIONS)
        ) + "}"
        source.write_text(code.replace(ENTRY, ENTRY.replace("c.px", "px.data()")
                                      .replace("c.py", "py.data()"))
                          .replace("for (int64_t bid = 0; bid < bn; ++bid) {",
                                   before + switch + "\nfor (int64_t bid = 0; bid < bn; ++bid) {"),
                          encoding="utf-8")
        return ref.parse_out(ref.build_and_run(str(source), temp))


def main():
    cases = ("valid", "bad_x_value", "bad_y_value", "bad_tiling", "swapped_buffers")
    outputs = [run(p) for p in ("v295-ptrtail", "v296-ptrxtail")]
    expected = [(True, True), (True, False), (False, True), (False, False), (False, False)]
    row0 = [i for i in range(4) for _ in range(3)]
    for i, name in enumerate(cases):
        for got, branch in zip(outputs, expected[i]):
            for bn in (1, 3, 7, 40):
                result = got[i, bn]
                assert result["CAN"] == 0
                if name == "bad_tiling":
                    assert result["UNW"] == 6
                    assert result["out"] == [-2] * 18 + [424242] * 6
                else:
                    assert result["UNW"] == 0
                    assert result["out"] == (row0 if branch else [-2] * 12) + [-2] * 12
        print(name, "y_tail/x_tail", *expected[i])

    # The tail predicates can both be true, yet the true-branch marker can
    # get zero matches against a different query placement or readout mapping.
    true_probe = np.asarray(outputs[0][0, 1]["out"]).reshape(2, 12)
    logical = ref.oracle(CASE).reshape(2, 12)
    rotated_blocks = np.roll(logical, 3, axis=1)
    assert np.mean(true_probe == logical) == 0.5
    assert np.mean(true_probe == rotated_blocks) == 0
    # Even with the published layout, a valid all-miss input needs no i labels.
    far_queries = [(px, py + 16) for px, py in POINTS]
    all_miss = dict(CASE, y=far_queries)
    assert np.mean(true_probe == ref.oracle(all_miss).reshape(2, 12)) == 0
    print("true-tail branch score: same placement 0.5; rotated query blocks 0.0")
    print("true-tail branch score: valid all-miss input 0.0")
    print("PASS: 40 kernel entries; fault injections were compiled only in temporary files")


if __name__ == "__main__":
    main()
