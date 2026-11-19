"""Check CSR compatibility and independent point-label behavior on the real v303 entry."""

import numpy as np

from search_tp2_host_chain import entry, fixtures, ref, run


BASE = entry.ROOT / "ops/radius/v301-pair-batch-gate"
TARGET = entry.ROOT / "ops/radius/v303-point-batch-labels"


def label_oracle(c):
    x, y = ref.mats(c)
    px, py = np.asarray(c["px"]), np.asarray(c["py"])
    slots = len(y) * c["K"]
    out = np.full((2, slots), -1, dtype=np.int64)
    if c["r"] == 0:
        return out.ravel().tolist()
    for i, point in enumerate(y):
        delta = x - point
        eligible = (px == py[i]) & ((delta * delta).sum(axis=1, dtype=np.float32) <= ref.r2_of(c))
        if c["ign"] and i < len(x):
            eligible[i] = False
        neighbors = np.flatnonzero(eligible)[:c["K"]]
        start = i * c["K"]
        out[0, start:start + len(neighbors)] = i
        out[1, start:start + len(neighbors)] = neighbors
    return out.ravel().tolist()


def main():
    for path in ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h"):
        assert (BASE / path).read_bytes() == (TARGET / path).read_bytes(), path
    csr = list(fixtures())
    for d in (2, 3):
        # Both pointer lengths happen to equal the number of points, but the CSR tails are valid.
        points = [(0,) * d] * 4
        csr.append(ref.case("csr_length_collision", d, 3, 1, False, [0, 1, 1, 4], [0, 0, 2, 4], points, points))
    rng = np.random.default_rng(1119303)
    labels = []
    for i in range(120):
        n, m, d, k = (int(rng.choice(v)) for v in ((5, 17, 31), (6, 13, 33), (2, 3), (1, 3, 8, 33)))
        points = rng.integers(-4, 5, (n, d)) / 4
        queries = points[rng.integers(0, n, m)]
        case = ref.case("labels", d, k, float(rng.choice((0, 1, 4))), i % 2 != 0,
                        [0, n], [0, m], points.tolist(), queries.tolist(), fp16=(i // 2) % 2)
        # Gaps and nonzero first labels can represent batches missing on one or both sides.
        case["px"] = sorted(rng.choice((0, 2, 4), n).tolist())
        case["py"] = sorted(rng.choice((0, 1, 4), m).tolist())
        labels.append(case)
    cases = csr + labels
    old, old_meta, old_rejected = run(cases, len(cases), package=BASE)
    new, new_meta, new_rejected = run(cases, len(cases), package=TARGET)
    assert not old_rejected and not new_rejected and old_meta == new_meta
    assert old.keys() == new.keys() and len(new) == 4 * len(cases)
    expected = [ref.oracle(c).tolist() for c in csr] + [label_oracle(c) for c in labels]
    changed = 0
    for (i, bn), result in new.items():
        assert result["out"] == expected[i] and not result["CAN"] and not result["UNW"], (i, bn)
        if i < len(csr):
            assert old[i, bn] == result
        else:
            changed += old[i, bn]["out"] != result["out"]
    assert changed > 0
    print(f"{4 * len(csr)} CSR executions unchanged, including CSR length collisions")
    print(f"{4 * len(labels)} label executions match reference; {changed} repaired")


if __name__ == "__main__":
    main()
