# -*- coding: utf-8 -*-
"""v2276：抓 CRASH 的 Windows 异常码（区分 AV=0xC0000005 / 栈溢出=0xC00000FD / 其它）。"""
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
name = 'dbg-k%d-m%d' % (K, M)
c = ab.case_of(name, N, M, 2, K, 6.000, ign=False, dtype='f32',
               seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7, bx=1, by=1)[1]
out = os.path.join(c6.OUTD, 'dbg_k%d_m%d.txt' % (K, M))
ab.REF.dump_case(c, ab.CASE)
q = subprocess.run([exe, ab.CASE, out, '1', '40', '0', '0', '0'],
                   capture_output=True, text=True, encoding='utf-8', errors='replace')
rc = q.returncode
print('rc=%d  hex=0x%08X' % (rc, rc & 0xFFFFFFFF))
print('  AV(0xC0000005)=%s  栈溢出(0xC00000FD)=%s' % (rc == 0xC0000005, rc == 0xC00000FD))
print('stderr tail:', (q.stderr or '')[-300:].replace('\n', ' | '))
print('out exists=%s size=%s' % (os.path.exists(out), os.path.getsize(out) if os.path.exists(out) else -1))
