# -*- coding: utf-8 -*-
"""单案定位：复现 suite 的 `rej-kw-m512`（n=8192 m=512 k=12 r=6.0 bn=40）。

用 `v2290_armprobe.build_exe`（带 @@ARM/@@XST 仪表）跑；`--cap2048` 变体在内存里把
cap 改回 2048（不落盘）⇒ 若 2048 绿、4096 红，则问题在**建窗/扫窗**而不是分批。

用法：python -B build\v2290_onecase.py [--cap2048]
"""
import importlib.util
import io
import os
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)

spec = importlib.util.spec_from_file_location('ap', os.path.join(ROOT, 'build', 'v2290_armprobe.py'))
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)          # 只借 build_exe / rs / ab（main 不跑：本文件不调用）

rs, ab = ap.rs, ap.ab
P90 = ap.P90
CAP2048 = '--cap2048' in sys.argv
PKG = P90 + ('-c2k' if CAP2048 else '')


def build(pkg, anchors):
    if not CAP2048:
        return ap.build_exe(pkg, anchors)
    # 内存里改：把 4096 改回 2048（临时包目录，不进 ops/）
    import shutil
    src = os.path.join(ROOT, 'ops', 'radius', P90)
    dst = os.path.join(ROOT, 'build', 'research', '2dtile', '_tmpcap', PKG)
    if os.path.isdir(dst):
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    k = os.path.join(dst, 'op_kernel', 'radius.cpp')
    t = io.open(k, encoding='utf-8').read()
    # 只把 ovf 阈值改回 2048（缓冲仍 4096 容量）⇒ 精确复刻 v2289 的 cap 语义
    for old, new in [('> 4096) { ovf', '> 2048) { ovf')]:
        assert old in t, old
        t = t.replace(old, new)
    io.open(k, 'w', encoding='utf-8', newline='\n').write(t)
    # 走 ap.build_exe 但换包根
    ap_root = os.path.join(ROOT, 'build', 'research', '2dtile', '_tmpcap')
    core = ab.SIM.extract_core(k)
    for old, new in list(rs.INJ) + anchors:
        assert core.count(old) == 1, old[:50]
        core = core.replace(old, new)
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1
        drv = drv.replace(old, new)
    import subprocess
    tu = os.path.join(rs.OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join([ap.__dict__ and '', ap.rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER,
                           ab.SIM.HALF_REF, '#define V2202_SHIM_INLINED 1', rs.SHIMBASE,
                           rs.SHIMTXT, ap.ABSSTUB, 'using namespace AscendC;',
                           '#define RADIUS_HAVE_VEC 1', core, rs.RUNTIME, drv + rs.DUMP]))
    exe = os.path.join(rs.OUTD, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        print(((p.stdout or '') + (p.stderr or ''))[-1500:])
        raise SystemExit('编译失败')
    return exe


def main():
    os.makedirs(rs.OUTD, exist_ok=True)
    anchors = [(ap.A_CSR90, ap.N_CSR90), (ap.A_RR, ap.N_RR), (ap.A_XST, ap.N_XST)]
    exe = build(PKG, anchors)
    print('编译 OK: %s' % PKG)
    for name, n, m, k, r in [('rejkw-m512', 8192, 512, 12, 6.0),
                             ('rejkw-m512-r2', 8192, 512, 12, 2.0),
                             ('rejkw-m512-r1', 8192, 512, 12, 1.0),
                             ('csr-k12-n8k', 8192, 4096, 12, 6.0)]:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(rs.OUTD, '%s_%s.txt' % (PKG, name))
        raw, err = ab.run(exe, case, out, 40, 0, 1, 0)
        if raw is None:
            print('%-14s CRASH %s' % (name, (err or '')[-120:]))
            continue
        ok, msg, det = rs.cmp_gold(raw, case)
        xst = [tuple(int(x) for x in t) for t in ap.RE_XST.findall(err or '')]
        arms = [tuple(t) for t in ap.RE_ARM.findall(err or '')]
        nh = sum(1 for t in arms if t[2] == '1')
        span = (sum(t[4] for t in xst) / float(len(xst))) if xst else -1.0
        fb = sum(1 for t in xst if t[3] == 0)
        nb = max([t[1] for t in xst], default=-1)
        print('%-14s %-5s 进臂=%2d nb=%d 桶=%d span=%6.0f 回退=%d %s' % (
            name, 'OK' if ok else 'DIFF', nh, nb, len(xst), span, fb,
            '' if ok else (det or msg)[:80]))
    return 0


sys.exit(main())
