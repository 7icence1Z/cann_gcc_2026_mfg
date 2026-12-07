from pathlib import Path
import argparse
import json

import numpy as np


def radius(x, y, ptr_x, ptr_y, r, max_num_neighbors, ignore_same_index):
    x = x.astype(np.float32)
    y = y.astype(np.float32)
    k = max_num_neighbors
    out = np.full((2, len(y), k), -1, dtype=np.int64)
    if r == 0:
        return [out.reshape(2, -1)]
    r32 = np.float32(r)
    for batch in range(min(len(ptr_x), len(ptr_y)) - 1):
        start, end = ptr_x[batch:batch + 2]
        for row in range(*ptr_y[batch:batch + 2]):
            delta = x[start:end] - y[row]
            sq = delta * delta
            d2 = sq[:, 0] + sq[:, 1]
            if x.shape[1] == 3:
                d2 += sq[:, 2]
            match = d2 <= r32 * r32
            if ignore_same_index and start <= row < end:
                match[row - start] = False
            ids = np.flatnonzero(match)[:k]
            out[0, row, :len(ids)] = row
            out[1, row, :len(ids)] = start + ids
    return [out.reshape(2, -1)]


def generate(root):
    root.mkdir(parents=True, exist_ok=True)
    attrs = [("r", "float", 1.0), ("max_num_neighbors", "int", 32),
             ("ignore_same_index", "bool", False)]
    ins = [("x", ["float", "float16"]), ("y", ["float", "float16"]),
           ("ptr_x", ["int64", "int64"]), ("ptr_y", ["int64", "int64"])]
    ir = [dict(op="Radius",
               input_desc=[dict(name=n, param_type="required", type=t, format=["ND", "ND"]) for n, t in ins],
               output_desc=[dict(name="out", param_type="required", type=["int64", "int64"], format=["ND", "ND"])],
               attr=[dict(name=n, type=t, default_value=v, param_type="optional") for n, t, v in attrs])]
    rng = np.random.default_rng(3160)
    x = rng.uniform(-1, 1, (1037, 3))
    y = rng.uniform(-1, 1, (35, 3))
    boundary = [[1, 0], [0, 0], [2, 0], [-1, 0]]
    cases = [
        ("inclusive_boundary", boundary, [[0, 0]], [0, 4], [0, 1], 1.0, 6, False),
        ("first_k", [[1, 0], [0, 0], [0, 0]], [[0, 0]], [0, 3], [0, 1], 1.0, 1, False),
        ("zero_radius", boundary, [[0, 0], [0, 0]], [0, 4], [0, 2], 0.0, 71, False),
        ("empty_batch_and_ignore", np.zeros((12, 2)), np.zeros((10, 2)),
         [0, 3, 3, 12], [0, 2, 6, 10], 1.0, 5, True),
        ("tile_boundaries", x, y, [0, 1037], [0, 35], 0.23, 31, False),
        ("ragged_batches", x, y, [0, 0, 501, 1037], [0, 0, 13, 35], 0.4, 32, True),
        ("large_k_tail", np.zeros((1050, 3)), np.zeros((5, 3)),
         [0, 1050], [0, 5], 1.0, 1105, True),
        ("nonzero_tile_start", [[8, 8, 8]] * 512 + [[0, 0, 0]],
         [[0, 0, 0]], [0, 513], [0, 1], 0.5, 4, False),
    ]
    definitions = []
    for dtype in ("float16", "float32"):
        for label, x, y, px, py, r, k, ignore in cases:
            name = f"{label}_{dtype}"
            tensors = []
            for (arg, _), vals, dt in zip(ins, (x, y, px, py), (dtype, dtype, "int64", "int64")):
                arr = np.asarray(vals, dtype=dt)
                path = root / f"{name}_{arg}.bin"
                arr.tofile(path)
                tensors.append(dict(name=arg, shape=list(arr.shape), format="ND",
                                    data_type=dt, param_type="required", data_path=str(path)))
            definitions.append(dict(case_name=name, op_name="Radius", expect_func=f"{Path(__file__).resolve()}:radius",
                                    input_desc=tensors,
                                    output_desc=[dict(name="out", format="ND", shape=[2, len(y) * k],
                                                      data_type="int64", param_type="required", err_threshold=[0, 0])],
                                    attr_desc=[dict(name=n, type=t, value=v, param_type="optional")
                                               for (n, t, _), v in zip(attrs, (r, k, ignore))]))
    for name, data in (("Radius.json", ir), ("correctness.json", definitions)):
        (root / name).write_text(json.dumps(data, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    generate(parser.parse_args().directory.resolve())
