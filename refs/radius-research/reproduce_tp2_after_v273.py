"""Run fixed Radius counterexamples through the v273 kernel entry on the CPU."""

from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import contract_oracle as ref

KERNEL = ROOT / "ops/radius/v273-v202-lineowner/op_kernel/radius.cpp"
MODES = ("off", "fast")


def run(cases, mode, separate=False):
    with TemporaryDirectory(prefix="radius-tp2-") as temp:
        source = Path(ref.gen_harness(cases, str(KERNEL), temp))
        if separate:
            text = source.read_text(encoding="utf-8")
            xy = "float d2 = a0 * a0 + a1 * a1;"
            xyz = "d2 = d2 + a2 * a2;"
            assert text.count(xy) == text.count(xyz) == 2
            text = text.replace(xy, "volatile float xx = a0 * a0, yy = a1 * a1; float d2 = xx + yy;")
            text = text.replace(xyz, "volatile float zz = a2 * a2; d2 = d2 + zz;")
            source.write_text(text, encoding="utf-8")
        exe = Path(temp) / "radius.exe"
        subprocess.run(["g++", "-O3", "-std=c++17", "-mfma", f"-ffp-contract={mode}",
                        str(source), "-o", str(exe)], check=True)
        return ref.parse_out(subprocess.check_output([str(exe)], text=True))


def cases():
    a, b = np.array([0x3E7EB74D, 0x3F77F41F], dtype=np.uint32).view(np.float32)
    for name, x0, fp16 in [
        ("fma_edge", (a, b), 0),
        ("fma_axis_swap", (b, a), 0),
        ("half_native_edge", (1 / 8, 127 / 128), 1),
        ("fp64_edge", (1, 2**-13), 0),
    ]:
        yield ref.case(name, 2, 1, 1, False, [0, 2], [0, 1], [x0, (0, 0)], [(0, 0)], fp16=fp16)
    # One flipped hit changes K labels but leaves row0 and occupancy intact.
    yield ref.case("fma_full", 2, 8, 1, False, [0, 9, 18], [0, 3, 10],
                   [(a, b), *[(0, 0)] * 8] * 2, [(0, 0)] * 10)
    yield ref.case("fma_3d", 3, 1, 1, False, [0, 2], [0, 1],
                   [(a, b, 0), (0, 0, 0)], [(0, 0, 0)])
    yield ref.case("one_x_two_y", 2, 1, 1, False, [0, 1], [0, 1, 2],
                   [(0, 0)], [(0, 0)] * 2)


def layout_collision():
    y = [(16 * i, 0) for i in range(40)]
    x = [p for i, p in enumerate(y) for _ in range(6 if i == 16 else 8)]
    case = ref.case("layout_collision", 2, 8, 1, False, [0, 158, 318], [0, 20, 40], x, y)
    fixed = ref.oracle(case).reshape(2, -1)
    valid = fixed[:, fixed[0] != -1]
    packed = np.pad(valid, ((0, 0), (0, 2)), constant_values=-1)
    marker = np.stack((np.repeat(np.arange(40), 8), np.full(320, -2)))
    assert np.count_nonzero(packed == -1) == 4
    assert np.count_nonzero(packed == marker) == 272
    assert (fixed != packed).sum(axis=1).tolist() == [48, 186]
    print("layout_collision: empty =", np.mean(packed == -1),
          "marker =", np.mean(packed == marker), "fixed =", np.mean(packed == fixed))


def marker_fault():
    case = ref.case("marker_fault", 2, 4, 1, False, [0, 4, 8], [0, 20, 40],
                    [(0, 0)] * 8, [(0, 0)] * 40)
    want = ref.oracle(case).reshape(2, 40, 4)
    marker = np.full_like(want, -3)
    marker[0, 10:15] = np.arange(10, 15)[:, None]
    marker[1] = -2
    matches_before = np.count_nonzero(marker == want)
    marker[1, [0, 2, 4, 6]] = 0
    matches_after = np.count_nonzero(marker == want)
    assert (matches_before, matches_after) == (20, 24)
    print("marker_fault: pristine =", matches_before / want.size, "injected =", matches_after / want.size)


def pitched_output():
    y = [(16 * i, 0) for i in range(4)]
    case = ref.case("pitch", 2, 3, 1, False, [0, 3, 6, 9, 12], [0, 1, 2, 3, 4],
                    [p for p in y for _ in range(3)], y)
    want = ref.oracle(case).reshape(2, 12)
    storage = np.full((2, 16), -1, dtype=np.int64)
    storage.ravel()[:24] = want.ravel()  # Code assumes the output pitch equals E.
    error = (storage[:, :12] != want).sum(axis=1)
    assert error.tolist() == [0, 12]
    print("pitched_output: wrong row0/row1 =", error.tolist())


def main():
    inputs = list(cases())
    outputs = {mode: run(inputs, mode) for mode in MODES}
    outputs["fast_separate"] = run(inputs, "fast", separate=True)
    expected = [ref.oracle(c).tolist() for c in inputs]
    for mode, got in outputs.items():
        for i, c in enumerate(inputs):
            for bn in (1, 3, 7, 40):
                rec = got[i, bn]
                assert not rec["CAN"] and not rec["UNW"]
                assert rec["out"] == got[i, 1]["out"]
                want = expected[i]
                if c["name"] == "one_x_two_y":
                    assert want == [0, -1, 0, -1]
                    want = [0, 1, 0, 0]
                elif mode == "fast" and c["name"] in ("fma_edge", "fma_3d"):
                    want = [0, 1]
                elif mode == "fast" and c["name"] == "fma_full":
                    want = want[:80] + [j + 1 for j in want[80:]]
                assert want == rec["out"], (mode, c["name"], bn)
    assert expected[2] == [0, 1] and expected[3] == [0, 0]
    for i, dtype in [(2, np.float16), (3, np.float64)]:
        points = np.asarray(inputs[i]["x"], dtype=dtype)
        distance2 = (points * points).sum(axis=1)
        first = int(np.flatnonzero(distance2 <= 1)[0])
        assert first != expected[i][1]
        print(inputs[i]["name"], "FP32 j =", expected[i][1], "alternative j =", first)
    for mode, result in outputs.items():
        print(mode, "boundary j =", result[0, 1]["out"][1],
              "full example precision =", np.mean(np.asarray(result[4, 1]["out"]) == expected[4]))
    print("one_x_two_y: v273", outputs["off"][6, 1]["out"], "ordinal batch", expected[6])
    print(f"PASS: {len(outputs)*len(inputs)*4} configurations; v273 source unchanged")
    layout_collision()
    marker_fault()
    pitched_output()


if __name__ == "__main__":
    main()
