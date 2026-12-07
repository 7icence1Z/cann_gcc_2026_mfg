# -*- coding: utf-8 -*-
# c4 大 m 覆盖：不新增冻结 CASES，直接用本地用例合成 m=5120 等形状，验 40 核逐字节 + sort32/mrg
import io, os, sys, zlib, re
import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_bigm')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS
import ab2dt as ab

RS.OUTD = ISO

# (底包名(决定点云与数据分布), n, m, k, r) —— 名字取冻结 c4 用例，种子同源，只放大 m
SHAPES = [
    ('csr-c4-d2k64-f32', 16385, 5120, 64, 6.0),
    ('csr-c4-d2k64-f32', 16385, 5120, 8, 6.0),
    ('csr-c4-d2k64-f32', 16385, 2560, 64, 6.0),
    ('csr-c4-n24k', 24576, 5120, 64, 6.0),
    ('csr-c4-m1600', 8192, 5120, 64, 6.0),
]


def main():
    exe, cdt = RS.build_exe(PKG, '_bigm')
    print('build', os.path.basename(exe), '%.2fs' % cdt)
    nfail = 0
    for name, n, m, k, r in SHAPES:
        try:
            c = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                           seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                           same=False, bx=1, by=1, half=400)[1]
        except Exception as e:
            print('%-16s CASE-FAIL %s' % (name, e))
            nfail += 1
            continue
        out = os.path.join(ISO, 'o_%s_%d_%d.txt' % (name, m, k))
        raw, err = ab.run(exe, c, out, 40)
        st = RS.parse_all(err or '')
        tag = 'sort32=%d mrg=%d csrok=%d csrno=%d' % (
            st.get('sort32', 0), st.get('mrg', 0), st.get('csrok', 0), st.get('csrno', 0))
        if raw is None:
            print('%-16s CRASH  %s  %s' % (name, tag, (err or '')[-300:]))
            nfail += 1
            continue
        v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
        g = ab.REF.golden(c, RS.cell_name(c))
        mm = int(c.y.shape[0])
        kk = int(c.k)
        if v.size != 2 * mm * kk:
            print('%-16s LEN %d != %d' % (name, v.size, 2 * mm * kk))
            nfail += 1
            continue
        bad = np.nonzero(v.reshape(2, mm, kk) != g.reshape(2, mm, kk))
        ok = len(bad[0]) == 0
        print('%-16s %s 差异 %d  查询 %d   %s' % (
            name, 'PASS' if ok else 'FAIL', len(bad[0]),
            len(set(bad[1].tolist())), tag))
        nfail += 0 if ok else 1
    print('RESULT:', 'PASS' if nfail == 0 else 'FAIL %d' % nfail)


if __name__ == '__main__':
    main()
