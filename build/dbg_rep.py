# -*- coding: utf-8 -*-
# 把某个用例落地成 case 文件，然后反复跑同一个 exe，看崩溃是否稳定复现。
import io, os, sys, zlib

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

name = sys.argv[1] if len(sys.argv) > 1 else 'csr-c4-d2k64-f32'
bn = int(sys.argv[2]) if len(sys.argv) > 2 else 40
reps = int(sys.argv[3]) if len(sys.argv) > 3 else 8
tag = sys.argv[4] if len(sys.argv) > 4 else ''


def find(nm):
    for spec in RS.CASES:
        if spec[0] == nm:
            return spec
    raise SystemExit('no such case: ' + nm)


nm, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = find(name)
case = ab.case_of(nm, n, m, d, k, r, ign=bool(ign), dtype=dt,
                  seed=(zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=(nm == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]

exe = os.path.join(RS.OUTD, '_v2277-flat-idx%s.exe' % tag)
if not os.path.exists(exe):
    exe, _cdt = RS.build_exe('v2277-flat-idx', tag)
    print('built %.2f s -> %s' % (_cdt, os.path.basename(exe)))
cf = os.path.join(RS.OUTD, '_dbgcase.txt')
ab.REF.dump_case(case, cf)

for i in range(reps):
    out = os.path.join(RS.OUTD, '_dbgout_%d.txt' % i)
    raw, err = ab.run(exe, case, out, bn)
    st = ab.parse_stat(err or '')
    print('rep%-2d %-6s csr=%s sort32=%s mrg=%s nbytes=%d' % (
        i, 'CRASH' if raw is None else 'ok',
        st.get('csr', '-'), st.get('sort32', '-'), st.get('mrg', '-'),
        0 if raw is None else len(raw)))
