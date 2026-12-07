# -*- coding: utf-8 -*-
"""c6 的 `k` 扫描诊断：`kW / kScal / kDir / stB` 到底在哪些 k 上成立（新建脚本，不改冻结文件）。

动机：T92 的 `v2278-c6-rowdirect` 8/8 Pass 但 **c6 零收益（186.841 µs）**。
      现有 `kDir` 门里带 `kW = ((k & 7) != 0)` ⇒ **k 是 8 的倍数时 `kW=0` ⇒ `kDir` 恒 false**
       ⇒ 若判题 c6 的 k ∈ {8,16,24,32,40,48,56,64}（c6 正是「K 大」那几格），整条行直写臂
       **一次都没跑过**，`stB`/Stage 6/`syncAll` 全部按老路走 ⇒ 与 T92 的「零收益」完全自洽。
本脚本把 k 从 8 扫到 64，打印每核的 `kW/kScal/kDir/stB` 与 golden 是否一致，只做诊断、不判 PASS/FAIL。

用法：python -B build\v2283_kprobe.py
"""
import importlib.util
import io
import os
import re
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
PKG = 'v2283-c6-ubsort'
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab

rs.INJ = list(rs.INJ)
rs.DECL = '#include <cstdio>\n' + rs.DECL

INJ_K = (
    '{ static int _k = 0; if (_k < 40) { ++_k; '
    'fprintf(stderr, "@@K bid=%d nq=%d q0=%d kDir=%d kScal=%d stB=%llu kW=%d halo=%d k=%d m=%d n=%d\\n", '
    '(int)a.bid, (int)nq, (int)q0, (int)kDir, (int)kScal, (unsigned long long)stB, (int)kW, (int)useHalo, '
    '(int)a.k, (int)a.m, (int)a.n); fflush(stderr); } }\n    '
)
rs.INJ.append(('    // ================= 阶段 6：读本核行区间的 cnt',
               '    ' + INJ_K + '// ================= 阶段 6：读本核行区间的 cnt'))

RE_K = re.compile(r'@@K bid=(-?\d+) nq=(\d+) q0=(-?\d+) kDir=(\d) kScal=(\d) stB=(\d+) kW=(\d) halo=(\d) k=(\d+) m=(\d+) n=(\d+)')


def build_exe(pkg):
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX: %s' % old[:50]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ 命中 %d: %s' % (core.count(old), old[:60])
        core = core.replace(old, new)
    parts = ['// 自动生成（build/v2283_kprobe.py） pkg=%s' % pkg,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(rs.OUTD, '_tu_%s_kp.cpp' % pkg)
    exe = os.path.join(rs.OUTD, '_%s_kp.exe' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    import subprocess
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    exe = build_exe(PKG)
    print('编译: OK')
    print('%-22s %-3s %-4s %-5s %-5s %-6s %-6s %-6s' % ('case', 'k', 'gold', 'kW', 'kScal', 'kDir核', 'stBmax', 'halo核'))
    print('-' * 96)
    for k in (8, 10, 12, 15, 16, 20, 24, 28, 32, 40, 48, 56, 64):
        for r in (0.126, 2.0):
            name = 'kp-k%-2d-r%s' % (k, ('sp' if r < 1 else 'dn'))
            case = ab.case_of(name, 8192, 4096, 2, k, r, ign=False, dtype='f32',
                              seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                              nohit=False, same=False, bx=1, by=1, half=400)[1]
            out = os.path.join(rs.OUTD, '%s_%s_b40.txt' % (PKG, name))
            raw, err = ab.run(exe, case, out, 40)
            if raw is None:
                print('%-22s %-3d CRASH' % (name, k))
                continue
            ok, msg, det = rs.cmp_gold(raw, case)
            ks = [tuple(int(x) for x in t) for t in RE_K.findall(err or '')]
            if not ks:
                print('%-22s %-3d %-5s (无 @@K)' % (name, k, 'OK' if ok else 'DIFF'))
                continue
            nkdir = sum(1 for t in ks if t[3] == 1)
            stbm = max(t[5] for t in ks)
            nhalo = sum(1 for t in ks if t[7] == 1)
            print('%-22s %-3d %-5s %-5d %-5d %-6d %-6d %-6d' % (
                name, k, 'OK' if ok else 'DIFF', ks[0][6], ks[0][4], nkdir, stbm, nhalo))
    return 0


if __name__ == '__main__':
    sys.exit(main())
