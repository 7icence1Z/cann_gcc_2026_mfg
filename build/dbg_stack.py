# -*- coding: utf-8 -*-
# 验证「40 线程 × 两层 189 KB UB 帧」是不是 0xC0000005 的来源：
# 同一份 TU 编两个 exe（默认栈 / 32 MB 栈），同用例各跑 N 次，比崩溃率。
# 用法: python -B build/dbg_stack.py <case> <bn> [reps]
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
PKG = 'v2277-flat-idx'
ISO = os.path.join(ROOT, 'build', 'v2202_suite', '_iso_%d' % os.getpid())
os.makedirs(ISO, exist_ok=True)

sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))
import run_suite as RS  # noqa: E402
import ab2dt as ab      # noqa: E402

RS.OUTD = ISO
ab.CASE = os.path.join(ISO, '_case_%d.txt' % os.getpid())

case_name = sys.argv[1] if len(sys.argv) > 1 else 'csr-c4-d2k64-f32'
bn = int(sys.argv[2]) if len(sys.argv) > 2 else 40
reps = int(sys.argv[3]) if len(sys.argv) > 3 else 8

spec = [x for x in RS.CASES if x[0] == case_name][0]
name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
print('case: n=%d m=%d d=%d k=%d r=%g' % (n, m, d, k, r))
case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]
ab.REF.dump_case(case, ab.CASE)

_, _ = RS.build_exe(PKG, '_stk')
tu = os.path.join(ISO, '_tu_%s_stk.cpp' % PKG)
assert os.path.exists(tu), tu

for label, extra in (('default', []), ('stack32M', ['-Wl,--stack,33554432'])):
    exe = os.path.join(ISO, '_stk_%s.exe' % label)
    cc = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread'] + extra + ['-o', exe, tu],
                        capture_output=True, text=True)
    if cc.returncode != 0:
        print('%s compile FAIL %s' % (label, cc.stderr[-800:]))
        continue
    bad = 0
    for i in range(reps):
        raw, err = ab.run(exe, case, os.path.join(ISO, 'o_%s_%d.txt' % (label, i)), bn)
        if raw is None:
            bad += 1
        elif i == 0:
            st = ab.parse_stat(err or '')
            print('  %-9s first: csr=%s sort32=%s' % (label, st.get('csr', '-'), st.get('sort32', '-')))
    print('%-9s crash %d/%d' % (label, bad, reps))
