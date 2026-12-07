# -*- coding: utf-8 -*-
# 单用例调试驱动：在 v2277 的 RadiusFlatIdx2 里插一个截断 return，编译，只跑 c4 那个用例。
# 用法: python -B build/dbg_flat.py <TAG>    TAG in {none,t1,t2,t3,t4}
import io, os, sys, zlib

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

P = os.path.join(ROOT, 'ops', 'radius', 'v2277-flat-idx', 'op_kernel', 'radius.cpp')
TAG = sys.argv[1] if len(sys.argv) > 1 else 'none'

MARK = 'if (true) { return false; }   // @@TRIPWIRE@@\n'
ANCHORS = {
    't1': '        PipeBarrier<PIPE_V>();\n        // 本子格的查询（矩形谓词）\n',
    't2': '        PipeBarrier<PIPE_V>();\n        for (int32_t b = 0; b < nqS; b += NB) {\n',
    't3': '            Duplicate(rowI, (int32_t)-1, 2 * nb * kk8);\n',
    't4': '            Cast(u.hits.ReinterpretCast<int64_t>(), rowI, RoundMode::CAST_NONE, 2 * nb * kk8);\n',
}

src = io.open(P, encoding='utf-8', newline='').read()
assert MARK not in src, 'tripwire already present'
if TAG != 'none':
    a = ANCHORS[TAG]
    assert src.count(a) == 1, 'anchor %s count=%d' % (TAG, src.count(a))
    src = src.replace(a, MARK + a, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(src)

try:
    exe, cdt = RS.build_exe('v2277-flat-idx', '_dbg')
    spec = ('csr-c4-d2k64-f32', 16385, 512, 2, 64, 6.0, 'f32', 0, False, 400, 1, 1, (40,))
    name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
    case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                      seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                      nohit=False, same=same, bx=bx, by=by, half=hf)[1]
    out = os.path.join(RS.OUTD, '_dbg_out.txt')
    raw, err = ab.run(exe, case, out, 40)
    st = ab.parse_stat(err or '')
    print('TAG=%s cdt=%.2fs raw=%s nbytes=%d' % (
        TAG, cdt, 'None' if raw is None else 'ok', 0 if raw is None else len(raw)))
    print('  stat=%r' % (st,))
    print('  err=%r' % ((err or '')[-400:],))
finally:
    s2 = io.open(P, encoding='utf-8', newline='').read()
    if MARK in s2:
        io.open(P, 'w', encoding='utf-8', newline='\n').write(s2.replace(MARK, '', 1))
