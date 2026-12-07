# -*- coding: utf-8 -*-
"""build/eeexit/h_measure.py — measure the per-query hit count `h` on the
`build/v1032_pc.py` fixtures (throwaway analysis; nothing here ships).

`h` is computed with the SAME predicate as the golden (`tools/radius_ref.py`
L595-599 / L693-697): d2 accumulated in float32 per dimension, hit iff
d2 <= float32(r*r), with ignore_same_index dropping the global pair j == i.

The fixtures are regenerated through `ab2dt.case_of` with the same seeds that
`v1032_pc.py` uses, so the data is bit-identical to what the local harness runs.
"""
import importlib.util
import io
import os
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

# name, n, m, d, k, r, dtype, ign, same, half   (verbatim from build/v1032_pc.py L43-52)
CASES = [
    ('cells-c4like-k64',     20000,  6000, 2,  64, 6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2,  64, 2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2,   8, 6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3,  32, 6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3,  64, 6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2,  32, 6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2,  16, 6.0, 'f32', True,  True,  400),
]

CHUNK = 64


def hits_per_query(c, chunk=CHUNK):
    """Exact per-query hit count, float32 predicate identical to the golden."""
    x = np.ascontiguousarray(c.x, dtype=np.float32)
    y = np.ascontiguousarray(c.y, dtype=np.float32)
    r32 = np.float32(c.r)
    r2 = np.float32(r32 * r32)
    n, m = x.shape[0], y.shape[0]
    dim = x.shape[1]
    out = np.empty(m, dtype=np.int64)
    for i0 in range(0, m, chunk):
        i1 = min(i0 + chunk, m)
        d2 = np.zeros((i1 - i0, n), dtype=np.float32)
        for dd in range(dim):
            t = x[:, dd][None, :] - y[i0:i1, dd][:, None]   # float32
            d2 += t * t                                     # float32, sequential over dims
        h = (d2 <= r2).sum(axis=1).astype(np.int64)
        if c.ignore_same:
            # golden 'attr'/'global' form: drop the pair j == i (global index)
            for k, i in enumerate(range(i0, i1)):
                if i < n:
                    h[k] -= 1
        out[i0:i1] = h
    return out


def main():
    print('%-22s %6s %6s %3s %4s %5s | %8s %8s %8s %8s | %6s %s' % (
        'case', 'n', 'm', 'd', 'k', 'r', 'h_min', 'h_med', 'h_mean', 'h_max',
        '%>=k', 'early-exit?'))
    print('-' * 118)
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        assert c.x.shape[0] == n and c.y.shape[0] == m, (name, c.x.shape, c.y.shape)
        h = hits_per_query(c)
        ge = int((h >= k).sum())
        frac = 100.0 * ge / m
        fires = 'YES' if ge > 0 else 'no'
        print('%-22s %6d %6d %3d %4d %5.1f | %8d %8.1f %8.2f %8d | %5.1f%% %s (%d/%d)' % (
            name, n, m, d, k, r, h.min(), np.median(h), h.mean(), h.max(),
            frac, fires, ge, m))
        # a couple of distribution percentiles
        qs = np.percentile(h, [1, 5, 50, 95, 99])
        print('    pct[1,5,50,95,99] = %s   h<k: %d/%d' % (
            ', '.join('%.1f' % v for v in qs), int((h < k).sum()), m))
    print('')
    print('NOTE: every fixture above is SYNTHETIC (ab2dt.cloud, step=0.5 over [-half,half]).')
    print('      h here is a property of the fabricated (n, r, half), not of the judge.')


sys.exit(main())
