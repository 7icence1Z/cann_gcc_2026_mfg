"""Generate fully specified, legal FP32 D2 single-batch v468/QBox replay.

Requires NumPy. Ties use FP32 subtraction, separate products and sum.
The fixture is not inferred from the Judge and is not a speed benchmark here.
"""
import argparse
import hashlib
from pathlib import Path
import numpy as np

M, N, K, R = 20480, 4096, 64, np.float32(.1875)


def make(kind):
    rng = np.random.default_rng(468)
    if kind == 'cluster':
        centers = np.asarray([(a, b) for a in (-1.5, -.5, .5, 1.5)
                              for b in (-1.5, -.5, .5, 1.5)], dtype='<f4')
        x = centers[rng.integers(0, 16, N)] + rng.uniform(-.085, .085, (N, 2)).astype('<f4')
        y = centers[rng.integers(0, 16, M)] + rng.uniform(-.085, .085, (M, 2)).astype('<f4')
        # Inert background leaves work for the new branch to reject.
        x[::4] = rng.uniform(-2, 2, (N//4, 2)).astype('<f4')
    else:
        x = rng.uniform(-2, 2, (N, 2)).astype('<f4')
        y = rng.uniform(-2, 2, (M, 2)).astype('<f4')
    out = np.full((2, M, K), -1, dtype='<i8')
    for i in range(0, M, 64):
        t = np.subtract(x[None, :, :], y[i:i+64, None, :], dtype=np.float32)
        t = np.multiply(t, t, dtype=np.float32)
        keep = np.add(t[..., 0], t[..., 1], dtype=np.float32) <= R*R
        for a, row in enumerate(keep, i):
            j = np.flatnonzero(row)[:K]
            out[0, a, :len(j)], out[1, a, :len(j)] = a, j
    return {'x.bin': x.tobytes(), 'y.bin': y.tobytes(),
            'ptrx.bin': np.asarray([0, N], dtype='<i8').tobytes(),
            'ptry.bin': np.asarray([0, M], dtype='<i8').tobytes(),
            'ref.bin': out.tobytes()}, int(np.count_nonzero(out[0] >= 0))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('kind', choices=('cluster', 'uniform'))
    args = parser.parse_args()
    result, hits = make(args.kind)
    args.root.mkdir(parents=True, exist_ok=True)
    for name, data in result.items():
        (args.root/name).write_bytes(data)
        print(name, len(data), hashlib.sha256(data).hexdigest())
    print(f'{args.kind}: N={N} M={M} K={K} r={R} hits={hits} pads/row={M*K-hits}')
