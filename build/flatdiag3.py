# -*- coding: utf-8 -*-
# 诊断 3：只让 0 号核把 8 个计数器写到 gO0[0..8)（int64），其余核不写、不复原、不早退。
# 槽位: 0=over 1=cW(写行数) 2=cEv(查询事件数) 3=cSub(nqS>0 的子格数)
#       4=cQBad(触线) 5=nqc 6=nbMax 7=cPool
import io
import os
import sys
import zlib

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_flatdiag3')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case.txt')


def patch(s):
    def rep(old, new, cnt=1):
        assert s.count(old) == cnt, (s.count(old), old[:70])
        return s.replace(old, new, cnt)

    s = rep('    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false',
            '    int32_t over = 0;\n'
            '    int32_t cW = 0, cEv = 0, cSub = 0, cQBad = 0, nbMax = 0, cPool = 0;')
    s = rep('if (nPool > PP) { over = true; continue; }',
            'if (nPool > PP) { over = 4; cPool++; continue; }')
    s = rep('if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }   // tripwire',
            'if (qi < 0 || qi >= (int32_t)m) { over = 5; cQBad++; continue; }')
    s = rep('        if (nqS == 0) { continue; }', '        if (nqS == 0) { continue; }\n        ++cSub;')
    s = rep('                rqi.SetValue((uint32_t)q, qi);',
            '                rqi.SetValue((uint32_t)q, qi);\n                ++cEv;')
    s = rep('                const int32_t irow = qidx * kk;',
            '                const int32_t irow = qidx * kk;\n                ++cW;')
    s = rep('    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);',
            '    if (bidI == 0) {\n'
            '        sv.SetValue(0u, (int64_t)over); sv.SetValue(1u, (int64_t)cW);\n'
            '        sv.SetValue(2u, (int64_t)cEv); sv.SetValue(3u, (int64_t)cSub);\n'
            '        sv.SetValue(4u, (int64_t)cQBad); sv.SetValue(5u, (int64_t)nqc);\n'
            '        sv.SetValue(6u, (int64_t)nbMax); sv.SetValue(7u, (int64_t)cPool);\n'
            '    }')
    s = rep('    DataCopy(gO0, sv[40], 40);',
            '    if (bidI == 0) { DataCopy(gO0, sv, 8); }')
    s = rep('    DataCopy(gO0, sv, 40);\n', '')
    s = rep('    if (all) { return false; }\n    return true;', '    (void)all;\n    return true;')
    return s


def case_of(cn):
    spec = [x for x in RS.CASES if x[0] == cn][0]
    name, nn, mm, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    return ab.case_of(name, nn, mm, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by,
                      half=hf)[1]


def main():
    names = sys.argv[1:] or ['csr-c4-d2k64-f32']
    s = io.open(P, encoding='utf-8', newline='').read()
    io.open(P, 'w', encoding='utf-8', newline='\n').write(patch(s))
    try:
        exe, cdt = RS.build_exe(PKG, '_diag3')
    finally:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('diag3-build %.2fs' % cdt)
    for cn in names:
        c = case_of(cn)
        out = os.path.join(ISO, 'o_%s.txt' % cn)
        raw, err = ab.run(exe, c, out, 40)
        if raw is None:
            print(cn, 'CRASH', err[-300:])
            continue
        toks = raw.split()
        v = np.array([int(t) for t in toks[1:]], dtype=np.int64)
        k = int(c.k)
        m = int(c.y.shape[0])
        d = v[:8]
        print('=== %s m=%d  core0: over=%d cW=%d cEv=%d cSub=%d cQBad=%d nqc=%d nbMax=%d cPool=%d'
              % (cn, m, d[0], d[1], d[2], d[3], d[4], d[5], d[6], d[7]))
        O = v.reshape(2, m * k)
        unt = int(((O[0] == 424242)).sum() // k)
        print('    未写行(按 o0 全 424242 计) =', unt)


if __name__ == '__main__':
    main()
