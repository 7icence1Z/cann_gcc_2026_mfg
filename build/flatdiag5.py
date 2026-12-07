# -*- coding: utf-8 -*-
# 逐核 over 归因：5 处 over=true 改成带编号 over=N，投票时把 over 原值当旗子写进 gO0[0..40)
import io, os, sys, zlib
import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
P = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_flatdiag5')
os.makedirs(ISO, exist_ok=True)
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS
import ab2dt as ab

RS.OUTD = ISO


def patch(s):
    assert s.count('bool over = false;') == 1
    assert s.count('over = true;') == 5, s.count('over = true;')
    assert s.count('if (all) { return false; }') == 1
    assert s.count('DataCopy(gO0, sv, 160);') == 1
    assert s.count('sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);') == 1
    s = s.replace('bool over = false;', 'int32_t over = 0;')
    for k in range(1, 6):
        s = s.replace('over = true;', 'over = %d;' % k, 1)
    s = s.replace('if (all) { return false; }', '(void)all;')
    s = s.replace('sv.SetValue((uint32_t)160, over ? (int64_t)1 : (int64_t)0);',
                  'sv.SetValue((uint32_t)160, (int64_t)over * 100000000LL + (int64_t)nRes * 10000LL + (int64_t)nqc);')
    s = s.replace('DataCopy(gO0, sv, 160);', '// restore off (diag)')
    return s


def main():
    cn = sys.argv[1] if len(sys.argv) > 1 else 'csr-c4-d2k64-f32'
    bn = int(sys.argv[2]) if len(sys.argv) > 2 else 40
    s = io.open(P, encoding='utf-8', newline='').read()
    new = patch(s)                      # 先算完再开写，绝不能在 patch 前截断源文件
    io.open(P, 'w', encoding='utf-8', newline='\n').write(new)
    try:
        exe, cdt = RS.build_exe(PKG, '_flatdiag5')
    finally:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
        assert io.open(P, encoding='utf-8', newline='').read() == s, 'RESTORE FAILED'
    spec = [x for x in RS.CASES if x[0] == cn]
    if spec:
        name, nn, mm, d, k, r, dt, ign, same, hf, bx, by, bns = spec[0]
        c = ab.case_of(name, nn, mm, d, k, r, ign=bool(ign), dtype=dt,
                       seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                       same=same, bx=bx, by=by, half=hf)[1]
    else:
        nm, nn, mm, kk_, rr = cn.split(',')       # 形如 "csr-c4-d2k64-f32,16385,5120,64,6.0"
        c = ab.case_of(nm, int(nn), int(mm), 2, int(kk_), float(rr), ign=False,
                       dtype='f32', seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                       same=False, bx=1, by=1, half=400)[1]
    out = os.path.join(ISO, 'o_%s.txt' % cn)
    raw, err = ab.run(exe, c, out, bn)
    if raw is None:
        print('CRASH', (err or '')[-400:])
        return
    v = np.array([int(t) for t in raw.split()[1:]], dtype=np.int64)
    codes = v[:160:4]
    names = {0: 'lim', 1: 'nRes+>RCAP', 2: 'nqc+>QCAP', 3: 'nPool>PP', 4: 'nqS>QCAP', 5: 'tripwire'}
    if True:
        print('%s bn=%d 逐核 (over,nRes,nqc):' % (cn, bn))
        for i, t in enumerate(codes.tolist()):
            print('   core %2d  over=%d nRes=%4d nqc=%4d' % (i, t // 100000000,
                                                             (t // 10000) % 10000, t % 10000))
        return
    print('%s bn=%d 逐核 over 码:' % (cn, bn), codes.tolist())
    for x in np.unique(codes):
        print('   %-12s x %d' % (names.get(int(x), '?'), int((codes == x).sum())))
    g = ab.REF.golden(c, RS.cell_name(c))
    kk = int(c.k)
    O = v.reshape(2, -1, kk)
    G = g.reshape(2, -1, kk)
    bad = np.nonzero(O != G)
    print('  差异 token', len(bad[0]), ' 差异查询', len(set(bad[1].tolist())))


if __name__ == '__main__':
    main()
