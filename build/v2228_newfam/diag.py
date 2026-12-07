# -*- coding: utf-8 -*-
"""v2228 门禁诊断：把新臂改成「写诊断码后立刻 return true」，从 o1 读回每核的门禁位与入参。
用法: python -B build/v2228_newfam/diag.py
"""
import io
import os
import shutil
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
SUITE = os.path.join(ROOT, 'build', 'v2202_suite')
sys.path.insert(0, SUITE)
os.chdir(ROOT)

import importlib.util
spec = importlib.util.spec_from_file_location('rs', os.path.join(SUITE, 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

PKG = 'v2228-c6-newfam'
OUTD = os.path.join(ROOT, 'build', 'v2228_newfam', '_out')
PROBE = 'v2228c6diag'

DIAG = r'''    { __gm__ int64_t *pp = reinterpret_cast<__gm__ int64_t *>(a.o1);
      int64_t c = 999000;
      if ((reinterpret_cast<uint64_t>(a.x) & 31u) != 0u) { c |= 1; }
      if ((((uint64_t)a.o0) & 63u) != 0u || (((uint64_t)a.o1) & 63u) != 0u) { c |= 2; }
      if (a.seg || a.bx != 1 || a.by != 1 || a.ignSame || a.probe) { c |= 4; }
      if (!(a.r > 0.0f) || !(a.r2 < 1.0e29f)) { c |= 8; }
      if (a.n < 2048 || a.n > 8192 || (a.n & 7) != 0) { c |= 16; }
      if (a.k < 9 || a.k > 31) { c |= 32; }
      if (a.m < 1024 || a.m > 32768) { c |= 64; }
      if (a.bn != 40 || a.bid < 0 || a.bid >= a.bn) { c |= 128; }
      { const int64_t qq = a.m * a.bid / a.bn;
        if (((qq & 3) != 0) || (((a.m * (a.bid + 1) / a.bn) - qq) & 3) != 0) { c |= 256; } }
      pp[a.bid * 8 + 0] = c;
      pp[a.bid * 8 + 1] = a.n;
      pp[a.bid * 8 + 2] = a.m;
      pp[a.bid * 8 + 3] = a.k;
      pp[a.bid * 8 + 4] = a.bn;
      pp[a.bid * 8 + 5] = a.bid;
      pp[a.bid * 8 + 6] = (int64_t)(a.probe ? 1 : 0) + (int64_t)(a.seg ? 2 : 0)
                          + (int64_t)a.bx * 10 + (int64_t)a.by * 100 + (int64_t)a.ignSame * 1000;
      pp[a.bid * 8 + 7] = (int64_t)(a.k);
      return true; }
'''

ANCHOR = ('    if constexpr (DD != 2 || FP16) { return false; } else {\n'
          '    (void)sync;\n')

# 第二段：Process 级探针（off / SMALL_US / USE_CSR / d / m / n / bn）
PROC_ANCHOR = ('    const int64_t off = static_cast<int64_t>'
               '(reinterpret_cast<uint64_t>(args_.o0) & 63u);\n')
PROC_DIAG = r'''    if (args_.bid == 0) {
        __gm__ int64_t *pp = reinterpret_cast<__gm__ int64_t *>(args_.o0);
        pp[0] = off;
        pp[1] = (SMALL_US ? 1 : 0) * 100 + (USE_CSR ? 1 : 0) * 10;
        pp[2] = (int64_t)td_.d * 1000 + (int64_t)td_.k;
        pp[3] = (int64_t)args_.m;
        pp[4] = (int64_t)args_.n;
        pp[5] = (int64_t)args_.bn;
        pp[6] = (int64_t)args_.probe + (int64_t)args_.seg * 10 + (int64_t)args_.bx * 100
                + (int64_t)args_.by * 1000;
        pp[7] = (int64_t)args_.ignSame;
        return;
    }
'''


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'arm'
    src = os.path.join(ROOT, 'ops', 'radius', PKG)
    dst = os.path.join(ROOT, 'ops', 'radius', PROBE)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    try:
        kp = os.path.join(dst, 'op_kernel', 'radius.cpp')
        t = io.open(kp, encoding='utf-8', newline='').read()
        if mode == 'proc':
            assert t.count(PROC_ANCHOR) == 1, 'proc anchor %d' % t.count(PROC_ANCHOR)
            t = t.replace(PROC_ANCHOR, PROC_ANCHOR + PROC_DIAG)
        else:
            assert t.count(ANCHOR) == 1, 'anchor %d' % t.count(ANCHOR)
            t = t.replace(ANCHOR, ANCHOR + DIAG)
        io.open(kp, 'w', encoding='utf-8', newline='\n').write(t)
        exe, dt = rs.build_exe(PROBE, '_v2228dg')
        print('诊断包(%s)编译 OK %.1f s' % (mode, dt))
        for (nm, n, m, k, bn) in (('diag-n8192-k12-m4320', 8192, 4320, 12, 40),
                                  ('diag-n6000-k31-m4320', 6000, 4320, 31, 40),
                                  ('diag-n6000-k12-m4320', 6000, 4320, 12, 40)):
            c = ab.case_of(nm, n, m, 2, k, 6.0, ign=False, dtype='f32', seed=11,
                           nohit=False, same=False, bx=1, by=1, half=400)[1]
            raw, err = ab.run(exe, c, os.path.join(OUTD, nm + '.txt'), bn)
            if raw is None:
                print('%s CRASH %s' % (nm, (err or '')[-200:]))
                continue
            toks = raw.split()
            E = int(toks[0])
            o0 = [int(x) for x in toks[1:1 + E]]
            if mode == 'proc':
                print('--- %s (bn=%d): off=%d SMALL_US/USE_CSR=%d d*1000+k=%d m=%d n=%d bn=%d fl=%d ign=%d'
                      % (nm, bn, o0[0], o0[1], o0[2], o0[3], o0[4], o0[5], o0[6], o0[7]))
                continue
            print('--- %s (bn=%d, E=%d)' % (nm, bn, E))
            hit = 0
            for bid in range(bn):
                base = bid * 8
                blk = o1[base:base + 8]
                if blk and blk[0] >= 999000:
                    hit += 1
                    if hit <= 3 or (blk[0] & 0x1FF) != 999000:
                        print('   core%-2d code=%d(mask=%d) n=%d m=%d k=%d bn=%d bid=%d fl=%d'
                              % (bid, blk[0], blk[0] - 999000, blk[1], blk[2], blk[3],
                                 blk[4], blk[5], blk[6]))
            print('   进入函数并写诊断的核数 = %d / %d' % (hit, bn))
    finally:
        if os.path.isdir(dst):
            shutil.rmtree(dst)


if __name__ == '__main__':
    sys.exit(main())
