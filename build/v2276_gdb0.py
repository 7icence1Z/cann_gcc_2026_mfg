# -*- coding: utf-8 -*-
"""v2276：-O0 gdb 抓 AV 栈 + 关键量（dst/cid/C/npA/pSE/n/a0/gO）。"""
import importlib.util
import os
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'build'))
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('c6', os.path.join(ROOT, 'build', 'v2270_c6run.py'))
c6 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c6)
ab = c6.ab
_DEAD = ('#if 0   /* TEST-ONLY: 喂回 kwCont 探针锚点 */\n'
         '                    bool kwCont = false;\n'
         '                                kwCont = false; break;\n'
         '#endif\n')
_orig = c6.ab.SIM.extract_core


def _patched(path):
    core = _orig(path)
    return core if 'bool kwCont = false;' in core else _DEAD + core


c6.ab.SIM.extract_core = _patched

PKG = sys.argv[1]
K, M, N = int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
exe = c6.build_tu(PKG, '_dbg', bnv_relax=True, arm_ret_true=False, dbg_print=False, force_c6=True)
tu = os.path.join(c6.OUTD, '_tu_%s_dbg.cpp' % PKG)
exe3 = os.path.join(c6.OUTD, '_%s_dbg_g0.exe' % PKG)
p = subprocess.run([ab.GXX, '-O0', '-g', '-std=c++17', '-w', '-pthread', '-o', exe3, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('-O0 -g 编译 rc=%d' % p.returncode)
if p.returncode != 0:
    print((p.stderr or '')[-2000:]); sys.exit(2)
name = 'dbg-k%d-m%d' % (K, M)
c = ab.case_of(name, N, M, 2, K, 6.000, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, bx=1, by=1)[1]
out = os.path.join(c6.OUTD, 'dbg_k%d_m%d.txt' % (K, M))
ab.REF.dump_case(c, ab.CASE)
QUERIES = ['p dst', 'p cid', 'p C', 'p n', 'p a0', 'p gO', 'p o1', 'p o', 'p hB',
           'p npA', 'p pSE', 'p stB', 'p fpSX', 'p q0', 'p q1']
cmd = ['C:\\mingw64\\bin\\gdb.exe', '--batch', '-ex', 'set pagination off', '-ex', 'run', '-ex', 'bt 8']
for q in QUERIES:
    cmd += ['-ex', q]
cmd += ['--args', exe3, ab.CASE, out, '1', '40', '0', '0', '0']
q = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
print((q.stdout or '')[-5000:])
