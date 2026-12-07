# -*- coding: utf-8 -*-
"""T105 · c6 `Σqn/m = 1.87` 归因探针（v2319 前置）。

打印 `RadiusGlobalCSR` 阶段的每个 (bid, cell) 行：
  bid, c, cLo, cHi(该格全局查询区间), qLo, qHi(与本核 [Q0i,Q1i) 的交), qn,
  Q0i, Q1i(本核全局查询切片), cB, cE(本核扫的格区间), S(格数)
由此可判三种重复：
  R1 核内跨格 : Σ_c qn > (Q1i-Q0i)          ⇒ 格的查询区间重叠 / qOff 划分非划分
  R2 跨核重叠 : Σ_bid (Q1i-Q0i) > m          ⇒ 核切片重叠
  R3 多批重入 : 同一 bid 的行出现 > 1 组 cB..cE ⇒ CSR 被调多次

用法：python -B build\\v2319_c6qn2.py [包名]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

ROOT = r'D:\cann_gcc_2026_mfg'
os.chdir(ROOT)
spec = importlib.util.spec_from_file_location('rs', os.path.join(ROOT, 'build', 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)
ab = rs.ab
PKG = sys.argv[1] if len(sys.argv) > 1 else 'v2318-best8-harvest'
OUT = os.path.join(ROOT, 'build', 'v2319_qn_out', PKG)
os.makedirs(OUT, exist_ok=True)

ANCH = 'const int32_t qn  = qHi - qLo;'
PRINT = (ANCH + '\n'
         '        fprintf(stderr, "@@C bid=%d c=%d cLo=%d cHi=%d qLo=%d qHi=%d qn=%d Q0i=%d Q1i=%d '
         'cB=%d cE=%d S=%d\\n",'
         ' (int)a.bid, (int)c, (int)cLo, (int)cHi, (int)qLo, (int)qHi, (int)qn,'
         ' (int)Q0i, (int)Q1i, (int)cB, (int)cE, (int)S); fflush(stderr);')
RE_C = re.compile(r'@@C bid=(-?\d+) c=(-?\d+) cLo=(-?\d+) cHi=(-?\d+) qLo=(-?\d+) qHi=(-?\d+) '
                  r'qn=(-?\d+) Q0i=(-?\d+) Q1i=(-?\d+) cB=(-?\d+) cE=(-?\d+) S=(-?\d+)')

CASES = [
    ('c6_k17_n8192_m12288', 8192, 12288, 17, 0.126),
    ('c6_k17_n8192_m24576', 8192, 24576, 17, 0.126),
    ('c6_k17_n4096_m12288', 4096, 12288, 17, 0.126),
    ('c6_k31_n8192_m24576', 8192, 24576, 31, 0.126),
    ('c6_k17_n8192_m24576_r2', 8192, 24576, 17, 2.0),
]


def build_exe():
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX %s' % old[:40]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp'))
    n = core.count(ANCH)
    print('包=%s  锚=%d' % (PKG, n))
    assert n == 1, 'anchor %d' % n
    core = core.replace(ANCH, PRINT)
    for old, new in rs.INJ:
        assert core.count(old) == 1, 'INJ %s' % old[:50]
        core = core.replace(old, new)
    parts = ['// autogen build/v2319_c6qn2.py pkg=%s' % PKG,
             '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
             rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             '#define V2202_SHIM_INLINED 1', rs.SHIMBASE, rs.SHIMTXT,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core,
             rs.RUNTIME, drv + rs.DUMP]
    tu = os.path.join(OUT, '_tu.cpp')
    exe = os.path.join(OUT, '_probe.exe')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        errs = [l for l in ((p.stdout or '') + (p.stderr or '')).split('\n') if 'error:' in l]
        sys.stderr.write('\n'.join(errs[:10]) + '\n')
        raise SystemExit('编译失败')
    return exe


def main():
    exe = build_exe()
    print('编译 OK（bn=40）')
    for name, n, m, k, r in CASES:
        case = ab.case_of(name, n, m, 2, k, r, ign=False, dtype='f32',
                          seed=(zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 11,
                          nohit=False, same=False, bx=1, by=1, half=400)[1]
        out = os.path.join(OUT, 'x_%s.txt' % name)
        raw, err = ab.run(exe, case, out, 40)
        ok = rs.cmp_gold(raw, case)[0] if raw is not None else None
        rows = [tuple(int(x) for x in mt.groups()) for mt in RE_C.finditer(err or '')]
        if not rows:
            print('%-24s gold=%-4s  0 行' % (name, 'OK' if ok else ('BAD' if ok is False else '?')))
            continue
        bybid = {}
        for r0 in rows:
            bybid.setdefault(r0[0], []).append(r0)
        r1 = []      # 核内跨格重复
        r2 = []      # 核切片总覆盖
        for bid, rr in sorted(bybid.items()):
            q0i, q1i = rr[0][7], rr[0][8]
            sqn = sum(x[6] for x in rr)
            r2.append(q1i - q0i)
            r1.append((sqn, q1i - q0i, sqn - (q1i - q0i)))
        sqn_all = sum(x[6] for x in rows)
        cov = sum(r2)
        worst = max(r1, key=lambda x: x[2])
        print('%-24s gold=%-4s 核=%-3d 行=%-5d S=%-4d | Sum(qn)=%-6d m=%-6d  比值=%.3f || 切片覆盖 Sum(Q1i-Q0i)=%-6d 比值=%.3f || 核内超额 max=%d' % (
            name, 'OK' if ok else ('BAD' if ok is False else '?'), len(bybid), len(rows),
            rows[0][11], sqn_all, m, (float(sqn_all) / m if m else 0), cov,
            (float(cov) / m if m else 0), worst[2]))
        # 逐核明细（只打前 3 个核）
        for bid, rr in sorted(bybid.items())[:3]:
            print('    bid=%2d cB..cE=%d..%d  每格 (c:qn)=%s' % (
                bid, rr[0][9], rr[0][10], ' '.join('%d:%d' % (x[1], x[6]) for x in rr[:12])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
