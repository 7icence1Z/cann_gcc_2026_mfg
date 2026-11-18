"""Verify cache-line ownership and export/check a fixed Radius device replay."""

import argparse
from pathlib import Path

import numpy as np

import test_v210_statement as entry
import radius_ref as io


def clustered(m, k, seed):
    rng = np.random.default_rng(seed)
    origin = 16 * np.arange(m) + rng.integers(0, 4, m)
    mid = m // 2
    groups = np.r_[rng.permutation(mid), mid + rng.permutation(m - mid)]
    x = [(a + c, 0) for a in origin for c in range(k)]
    y = [(origin[g], 0) for g in groups]
    case = entry.ref.case(f"clusters_{m}_{k}_{seed}", 2, k, k - 1, False,
                          [0, mid * k, m * k], [0, mid, m], x, y, fp16=seed % 2)
    expected = np.stack((np.repeat(np.arange(m), k),
                         (groups[:, None] * k + np.arange(k)).ravel()))
    return case, expected


def fixtures():
    case = entry.ref.case("semantics", 2, 3, 4, False, [0, 2, 4], [0, 1, 2],
                          [(j, 0) for j in range(4)], [(0, 0)] * 2)
    expected = np.array([[0, 0, -1, 1, 1, -1], [0, 1, -1, 2, 3, -1]])
    prefix = dict(case, name="unassigned_prefix", py=[1, 1, 2])
    yield case, expected
    yield prefix, np.array([[-1, -1, -1, 1, 1, -1], [-1, -1, -1, 2, 3, -1]])
    for seed in range(32):
        yield clustered(40, 4, seed)
        yield clustered(41, 5, seed)


def verify():
    tests = list(fixtures())
    cases, outputs = zip(*tests)
    min_writers = {}
    kernel = entry.ROOT / "ops/radius/v269-verdict/op_kernel/radius.cpp"
    result = entry.run_kernel(kernel, cases, min_writer_counts=min_writers)
    for (i, blocks), got in result.items():
        np.testing.assert_array_equal(got, outputs[i], err_msg=f"{cases[i]['name']}, bn={blocks}")
        if cases[i]["name"].startswith("clusters_"):
            assert min_writers[i, blocks] >= (1 if blocks == 1 else 2)
    print(f"{len(result)} closed-form configurations; all 8 output alignments agree.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--export", type=Path, help="write three fixed inputs and expected outputs")
    action.add_argument("--compare", nargs=2, metavar=("NAME", "ACTUAL"))
    args = parser.parse_args()
    replay = {"semantics": next(fixtures()), "aligned": clustered(40, 4, 0),
              "seam": clustered(41, 5, 1)}
    if args.export:
        args.export.mkdir(parents=True, exist_ok=True)
        for name, (c, want) in replay.items():
            dtype = "f16" if c["fp16"] else "f32"
            case = io.CASE(x=c["x"], y=c["y"], r=c["r"], k=c["K"], ptr_x=c["px"],
                           ptr_y=c["py"], ignore_same=bool(c["ign"]), dtype=dtype)
            io.dump_case(case, args.export / f"{name}.case.txt")
            io.dump_out(want, args.export / f"{name}.expected.txt")
        return 0
    if args.compare:
        name, actual = args.compare
        if name not in replay:
            parser.error(f"unknown replay {name}: choose from {', '.join(replay)}")
        case, want = replay[name]
        got = io.load_out(actual)
        if got.shape != want.shape:
            print(f"Shape mismatch: {got.shape} != {want.shape}")
            return 1
        different = got != want
        if different.any():
            row, slot = np.argwhere(different)[0]
            query, neighbor = divmod(int(slot), case["K"])
            print(f"Mismatches per row: {different.sum(axis=1).tolist()}; "
                  f"first at row={row}, query={query}, neighbor={neighbor}: "
                  f"got {got[row, slot]}, expected {want[row, slot]}")
            return 1
        print(f"Exact match: {want.size} int64 entries.")
        return 0
    verify()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
