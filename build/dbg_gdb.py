# -*- coding: utf-8 -*-
# 用 gdb 抓崩溃点：拿 suite 生成的同一份 TU，用 -O1 -g 重编，然后 gdb -batch 跑一次。
# 用法: python -B build/dbg_gdb.py <case> <bn>
import io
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
opt = sys.argv[3] if len(sys.argv) > 3 else '-O1'

spec = [x for x in RS.CASES if x[0] == case_name][0]
name, n, m, d, k, r, dt, ign, same, hf, bx, by, bns = spec
case = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt,
                  seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                  nohit=(name == 'nohit-d2k8-f32'), same=same, bx=bx, by=by, half=hf)[1]
ab.REF.dump_case(case, ab.CASE)

tu = os.path.join(ISO, '_tu_%s_gdb.cpp' % PKG)
exe, _ = RS.build_exe(PKG, '_gdb')
exe = os.path.join(ISO, '_gdb.exe')
cc = subprocess.run([ab.GXX, opt, '-g', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                    capture_output=True, text=True)
print('compile rc=%d' % cc.returncode)
if cc.returncode != 0:
    print(cc.stderr[-3000:])
    raise SystemExit(1)
out = os.path.join(ISO, 'gdb_out.txt')
gdb = os.path.join(os.path.dirname(ab.GXX), 'gdb.exe')
pr = subprocess.run([gdb, '-batch', '-ex', 'set pagination off', '-ex', 'run',
                     '-ex', 'echo \\n===== BT =====\\n', '-ex', 'bt 30',
                     '-ex', 'echo \\n===== THREADS =====\\n', '-ex', 'info threads',
                     '--args', exe, ab.CASE, out, '1', str(bn), '0', '0', '0'],
                    capture_output=True, text=True)
print(pr.stdout[-6000:])
print('gdb err:', pr.stderr[-1500:])
