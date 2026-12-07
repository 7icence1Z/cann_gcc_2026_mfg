# -*- coding: utf-8 -*-
"""v2276：定位 `m=20480, k=12, bn=40` 的 CRASH 根因（只读冻结包，不改任何冻结文件）。

做法：走 v2270_c6run.build_tu 生成 **同一份** TU，再用 `-fsanitize=address -g -O1` 重编，
手工复刻 `ab.run` 的调用，抓 ASAN 报告（函数名 + 行号）。
"""
import importlib.util
import io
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
run, rs, ab = c6.run, c6.rs, c6.ab

_DEAD = ('#if 0   /* TEST-ONLY: 喂回 v2270 的 kwCont 探针锚点 */\n'
         '                    bool kwCont = false;\n'
         '                                kwCont = false; break;\n'
         '#endif\n')
_orig = c6.ab.SIM.extract_core


def _patched(path):
    core = _orig(path)
    if 'bool kwCont = false;' not in core:
        core = _DEAD + core
    return core


c6.ab.SIM.extract_core = _patched

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2272-csr-prefix-c6'
K = int(sys.argv[2]) if len(sys.argv) > 2 else 12
M = int(sys.argv[3]) if len(sys.argv) > 3 else 20480
N = int(sys.argv[4]) if len(sys.argv) > 4 else 8192
TAG = '_dbg'
SAN = ('-fsanitize=address', '-g', '-O1')

exe = c6.build_tu(PKG, TAG, bnv_relax=True, arm_ret_true=False, dbg_print=False, force_c6=True)
tu = os.path.join(c6.OUTD, '_tu_%s%s.cpp' % (PKG, TAG))
exe2 = os.path.join(c6.OUTD, '_%s%s_asan.exe' % (PKG, TAG))
p = subprocess.run([ab.GXX] + list(SAN) + ['-std=c++17', '-w', '-pthread', '-o', exe2, tu],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('ASAN 编译 rc=%d' % p.returncode)
if p.returncode != 0:
    print((p.stderr or '')[-3000:])
    sys.exit(2)

name = 'dbg-k%d-m%d' % (K, M)
c = ab.case_of(name, N, M, 2, K, 6.000, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, bx=1, by=1)[1]
out = os.path.join(c6.OUTD, 'dbg_k%d_m%d.txt' % (K, M))
ab.REF.dump_case(c, ab.CASE)
q = subprocess.run([exe2, ab.CASE, out, '1', '40', '0', '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
print('run rc=%s (0=正常, 1=ASAN 报错, 其它=异常码)' % q.returncode)
err = q.stderr or ''
print('---- stderr 尾部 6000 字 ----')
print(err[-6000:])
