# -*- coding: utf-8 -*-
# 投票机制取证：把 save 后的 sv[0..40) 与 restore 后的 sv[0..40) 分别 dump 到输出尾部
import io
import os
import sys
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_votedbg')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO


def patch(s):
    def rep(old, new, cnt=1):
        assert s.count(old) == cnt, (s.count(old), old[:70])
        return s.replace(old, new, cnt)

    s = rep('''    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();''',
            '''    DataCopy(sv, gO0, 40);
    PipeBarrier<PIPE_ALL>();
    DataCopy(gO0[(uint32_t)(2 * m * kk - 40)], sv, 40);   // DBG: save 后
    PipeBarrier<PIPE_ALL>();''')
    s = rep('''    DataCopy(gO0, sv, 40);
    PipeBarrier<PIPE_ALL>();''',
            '''    DataCopy(gO0[(uint32_t)(2 * m * kk - 80)], sv, 40);   // DBG: restore 后
    DataCopy(gO0, sv, 40);
    PipeBarrier<PIPE_ALL>();''')
    s = rep('if (all) { return false; }', '(void)all;')
    return s


def main():
    cn = sys.argv[1] if len(sys.argv) > 1 else 'csr-c4-d2k64-f32'
    s = io.open(P, encoding='utf-8', newline='').read()
    io.open(P, 'w', encoding='utf-8', newline='\n').write(patch(s))
    try:
        exe, cdt = RS.build_exe(PKG, '_votedbg')
    finally:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    spec = [x for x in RS.CASES if x[0] == cn][0]
    name, nn, mm, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    c = ab.case_of(name, nn, mm, d, k, r, ign=bool(ign), dtype=dt,
                   seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                   same=same, bx=bx, by=by, half=hf)[1]
    out = os.path.join(ISO, 'o_%s.txt' % cn)
    raw, err = ab.run(exe, c, out, 40)
    if raw is None:
        print('CRASH', err[-400:])
        return
    v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
    E = v.size
    kk = int(c.k)
    print('E', E, 'k', kk)
    print('save 后 sv[0..40)  =', v[E - 40:].tolist())
    print('输出 q0 i 行 [0..40) =', v[:40].tolist())
    g = ab.REF.golden(c, RS.cell_name(c))
    print('gold  q0 i 行 [0..40) =', g.reshape(2, -1, kk)[0, 0, :40].tolist())
    bad = np.nonzero(v[E - 80:E - 40] != v[E - 40:])[0]
    print('restore 后与 save 后不同的槽位', bad.tolist())


if __name__ == '__main__':
    main()
