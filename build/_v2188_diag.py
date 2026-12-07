# -*- coding: utf-8 -*-
# 一次性诊断：为什么某 shape 在 RadiusGlobalCSR 里 return false（打印回退点）。
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
OUTD = os.path.join(HERE, 'v2188_verify_out')
os.makedirs(OUTD, exist_ok=True)


def _load(p, n):
    s = importlib.util.spec_from_file_location(n, p)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


ab = _load(os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py'), 'ab2dt')
V = _load(os.path.join(ROOT, 'build', 'v2188_verify.py'), 'v2188_verify')
A = V.A

PATCH = [
    ('    if (a.seg || a.bn != 40) { return false; }',
     '    if (a.seg || a.bn != 40) { if (a.bid==0) std::fprintf(stderr,"RF0 seg/bn\\n"); return false; }'),
    ('    if (npt <= 0 || nq <= 0) { return false; }',
     '    if (npt <= 0 || nq <= 0) { if (a.bid==0) std::fprintf(stderr,"RF1 npt=%lld nq=%lld\\n",(long long)npt,(long long)nq); return false; }'),
    ('    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { return false; }',
     '    if (nq > (int64_t)RadiusCsrUB<DD>::pcap) { if (a.bid==0) std::fprintf(stderr,"RF2 nq=%lld pcap=%d\\n",(long long)nq,(int)RadiusCsrUB<DD>::pcap); return false; }'),
    ('            if (!picked) { return false; }                        // 判据与核号无关 ⇒ 40 核一致回退',
     '            if (!picked) { if (a.bid==0) std::fprintf(stderr,"RF3 D2 gate gO=%llu\\n",(unsigned long long)gO); return false; }'),
    ('    if (bad) { return false; }                    // 退化网格：40 核一致回退',
     '    if (bad) { if (a.bid==0) std::fprintf(stderr,"RF6 bad gn=%d,%d,%d span=%.6f,%.6f,%.6f r=%.6f\\n",gn[0],gn[1],gn[2],gmx[0]-gmn[0],gmx[1]-gmn[1],gmx[2]-gmn[2],a.r); return false; }'),
]


def main():
    kpath = os.path.join(ROOT, 'ops', 'radius', V.BASE, V.KERN)
    core = ab.SIM.extract_core(kpath)
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int64_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int64_t)src.p[k]; }', 'cast64')
    core = A._sub1(core,
                   'for (int32_t k = 0; k < count; ++k) { dst.SetValue((uint32_t)k, (int32_t)src.GetValue((uint32_t)k)); }',
                   'for (int32_t k = 0; k < count; ++k) { dst.p[k] = (int32_t)src.p[k]; }', 'cast32')
    # 把 RadiusGlobalCSR 里**每一条** return false（按原始行号打标）都改成带打印的版本
    lines = io.open(kpath, encoding='utf-8', newline='').read().split('\n')
    n_pt = 0
    for i in range(3916, len(lines)):
        ln = lines[i]
        if 'return false;' not in ln or ln.lstrip().startswith('//'):
            continue
        stamp = ('{ if (a.bid==0) std::fprintf(stderr,"RF@@ n=%lld m=%lld k=%lld r=%.6f\\n",'
                 '(long long)a.n,(long long)a.m,(long long)a.k,(double)a.r); return false;}').replace('@@', str(i + 1))
        new = ln.replace('return false;', stamp)
        if core.count(ln) != 1:
            print('  (skip %d: 出现 %d 次)' % (i + 1, core.count(ln)))
            continue
        core = core.replace(ln, new)
        n_pt += 1
    core = core.replace('    if (a.seg || a.bn != 40) {',
                        '    if (a.bid==0) std::fprintf(stderr,"ENTER n=%lld m=%lld k=%lld r=%.6f ign=%d\\n",'
                        '(long long)a.n,(long long)a.m,(long long)a.k,(double)a.r,(int)a.ignSame);\n'
                        '    if (a.seg || a.bn != 40) {', 1)
    print('  return false 打点数 = %d' % n_pt)
    shim = A.patch_shim(io.open(A.SHIM, encoding='utf-8').read())
    parts = ['#include <cstdio>', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             A.MYGLOB, shim, A.SORT_ONLY, A.HOOK, 'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1', core, V.DRV]
    tu = os.path.join(OUTD, '_tu_diag.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_diag.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('compile failed')
    for c in [('c6-k24', 8192, 8192, 2, 24, 0.126, 0, 0, 0),
              ('c5j-k32', 61440, 4095, 3, 32, 0.100, 0, 0, 0),
              ('c6-k32', 4096, 4096, 2, 32, 0.126, 0, 0, 0)]:
        print('---', c[0])
        r = subprocess.run([exe] + [str(x) for x in (c[1], c[2], c[3], c[4], '%.6f' % c[5],
                                                    c[6], c[7], c[8], os.path.join(OUTD, 'diag.bin'))],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        print('  rc=%d' % r.returncode)
        for ln in (r.stderr or '').split('\n')[:6]:
            print('  ', ln)
        print('  ', (r.stdout or '').split('\n')[0][:160])


if __name__ == '__main__':
    main()
