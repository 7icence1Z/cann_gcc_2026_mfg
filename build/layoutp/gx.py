# -*- coding: utf-8 -*-
"""快夹具生成器：只造输入 + 零参考，不跑参考实现。
用途：**只做时间 A/B**（两臂 OUTBIN 相同即可比较），因此不需要真 ref。
gen_fx2.py 的种子裕度判据要求 m*n 条距离全部离阈值 >1e-5，这在 1e6 量级上不可能满足 ⇒ 大形必须用这个。

    python -X utf8 -B build/layoutp/gx.py <outdir> m K n D bx by fp32|fp16 [seed]
"""
import pathlib
import sys

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')


def main():
    outdir = pathlib.Path(sys.argv[1])
    m, K, n, D, bx, by = (int(sys.argv[i]) for i in range(2, 8))
    dt = sys.argv[8]
    seed = int(sys.argv[9]) if len(sys.argv) > 9 else 20261122
    h16 = dt == 'fp16'
    hits = max(1, min(int(round(0.12125 * K)), K))
    per = n / float(bx)
    if D == 2:
        r = float(np.sqrt(hits / (np.pi * per)))
    elif D == 3:
        r = float(np.cbrt(3.0 * hits / (4.0 * np.pi * per)))
    else:
        r = float((hits / (per * (2.0 ** D))) ** (1.0 / D))
    rs = np.random.RandomState(seed)
    x = rs.rand(n, D).astype(np.float32)
    y = rs.rand(m, D).astype(np.float32)
    if h16:
        x = x.astype(np.float16).astype(np.float32)
        y = y.astype(np.float16).astype(np.float32)
    px = np.array([int(n * b / bx) for b in range(bx + 1)], np.int64)
    py = np.array([int(m * b / by) for b in range(by + 1)], np.int64)
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / 'x.bin').write_bytes(x.astype(np.float16 if h16 else np.float32).tobytes())
    (outdir / 'y.bin').write_bytes(y.astype(np.float16 if h16 else np.float32).tobytes())
    (outdir / 'ptrx.bin').write_bytes(px.astype(np.int64).tobytes())
    (outdir / 'ptry.bin').write_bytes(py.astype(np.int64).tobytes())
    # 零参考：本夹具只做时间 A/B，verify 必然 FAIL，不看 mismatch 数
    (outdir / 'ref.bin').write_bytes(b'\x00' * (16 * m * K))
    (outdir / 'meta.txt').write_text('%d %d %d %d %d %d %.6f %s' % (m, K, n, D, bx, by, r, dt),
                                     encoding='utf-8')
    print('GX %s  m=%d K=%d n=%d D=%d bx=%d by=%d r=%.6f %s  x=%dB y=%dB ref=%dB(zero)'
          % (outdir, m, K, n, D, bx, by, r, dt,
             (outdir / 'x.bin').stat().st_size, (outdir / 'y.bin').stat().st_size,
             (outdir / 'ref.bin').stat().st_size))


if __name__ == '__main__':
    main()
