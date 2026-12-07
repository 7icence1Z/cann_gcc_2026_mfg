# -*- coding: utf-8 -*-
# 单次跑（带超时），打印 returncode / STAT / 输出字节数。
# 用法: python -B build/dbg_one.py <case> <bn> [timeout_s] [tag]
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
tos = int(sys.argv[3]) if len(sys.argv) > 3 else 90
tag = sys.argv[4] if len(sys.argv) > 4 else '_one'

spec = [x for x in RS.CASES if x[0] == case_name][0]
name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
print('case n=%d m=%d d=%d k=%d r=%g' % (n, m, d, k, r), flush=True)
case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]
ab.REF.dump_case(case, ab.CASE)
exe, cdt = RS.build_exe(PKG, tag)
print('build %.2fs' % cdt, flush=True)
out = os.path.join(ISO, 'one_out.txt')
try:
    p = subprocess.run([exe, ab.CASE, out, '1', str(bn), '0', '0', '0'],
                       capture_output=True, text=True, timeout=tos)
    print('rc=%d out=%d B' % (p.returncode, os.path.getsize(out) if os.path.exists(out) else -1))
    print('STDERR tail:\n' + (p.stderr or '')[-1200:])
except subprocess.TimeoutExpired:
    print('TIMEOUT after %ds' % tos)
