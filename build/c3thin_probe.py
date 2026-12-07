# -*- coding: utf-8 -*-
"""c3 瘦机身（v2440-c3thin）专用探针 —— 不是常设门禁，只为本炮取证。

`build/v2202_suite/run_suite.py` 的 34 用例有两个结构性盲区（AGENTS §9 ⑳）：
 ① 每核工作量 / 分区相关的新分支在 `bn=1` 下零覆盖 ⇒ 必须另跑 `bn=40`（判题机拓扑）；
 ② 全绿 ≠ 新分支真跑了（`v1231-idrow` / `v1290-qtile8` 的前车之鉴）。
本脚本复用**同一套** TU 组装（shim_sort + DRVFIX 的 64 B 对齐 + `a.bn/a.bid`），另加：
 A. **逐字节对拍父包**：c3 真 shape + 边界（r=0 / 无命中 / 恰好 K−1 / K / K+1 / 顶满截断 / ignSame 开与关）；
 B. **插桩计数**：launch / 参与的（查询,块）对数 / 落行命中数 / UB 预算 `uEnd`；
 C. **bn=40 逐核 `ok` + `Σnq == m`**，并对七格各造一条同 shape 反例证明它们**不进**新臂。

用法: python -X utf8 -B build/c3thin_probe.py [child] [parent]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))

_spec = importlib.util.spec_from_file_location('v2202_suite', os.path.join(HERE, 'v2202_suite', 'run_suite.py'))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)
ab = rs.ab

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
CHILD = argv[0] if argv else 'v2440-c3thin'
PARENT = argv[1] if len(argv) > 1 else 'v2335-us4-fma'

OUTD = os.path.join(HERE, 'research', '2dtile', '_c3thin')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

REPORT = r'''
namespace { struct C3ThinReport { ~C3ThinReport() {
    long long s = 0; int k = 0;
    for (int b = 0; b < 64; ++b) { if (g_c3thin_ok[b]) { ++k; s += g_c3thin_nq[b]; } }
    fprintf(stderr, "C3THIN launch=%lld uend=%lld blk=%lld qpairs=%lld hits=%lld cores_ok=%d sum_nq=%lld\n",
            g_c3thin_launch, g_c3thin_uend, g_c3thin_blk, g_c3thin_q, g_c3thin_hit, k, s);
    fprintf(stderr, "C3THIN_CORE");
    for (int b = 0; b < 64; ++b) {
        if (g_c3thin_ok[b] || g_c3thin_nq[b]) { fprintf(stderr, " %d:%lld/%lld", b, g_c3thin_ok[b], g_c3thin_nq[b]); }
    }
    fprintf(stderr, "\n");
} } g_c3thin_report; }
'''


def build(pkg, tag, probe):
    kern = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kern), kern
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = '\n'.join(l for l in f.read().split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点: %s' % old[:60]
        drv = drv.replace(old, new)
    core = ab.SIM.extract_core(kern)
    for old, new in rs.INJ:
        assert core.count(old) == 1, '%s 插桩锚点: %s' % (pkg, old[:60])
        core = core.replace(old, new)
    parts = [
        '// 自动生成，勿手改（build/c3thin_probe.py）  pkg=%s' % pkg,
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE,
        rs.SHIMTXT,
        'using namespace AscendC;',
        ('#define V2440_C3THIN_PROBE 1' if probe else '// 无插桩（父包）'),
        '#define RADIUS_HAVE_VEC 1',
        core, rs.RUNTIME, drv + rs.DUMP + (REPORT if probe else ''),
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (tag, pkg))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (tag, pkg))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def mk_near(name, n, m, d, near, r, k, dt):
    """精确命中数构造：`near` 个点在 r 内，其余甩到 2048 远处（fp16 精确可表示）⇒ 每查询恰好 `near` 个命中。"""
    rng = np.random.default_rng(20261204)
    # 全部坐标落在 fp16 精确可表示的格点上：远点 = 1024 + 2k（该区间 fp16 间距恰为 2），近点 = 0.25 的倍数
    gx = (np.float32(1024.0) + np.float32(2.0) * rng.integers(0, 400, size=(n, d)).astype(np.float32))
    gx[:near] = np.float32(0.25) * rng.integers(-4, 5, size=(near, d)).astype(np.float32)
    gy = np.zeros((m, d), np.float32)
    c = ab.REF._mk_case(gx, gy, r, k, [0, n], [0, m], ignore_same=False, dtype=dt)
    return (name, c)


# name               n      m     d  k     r     dt   ign mode    half bx by  near
CASES = [
    ('c3-real-h49',  17515,  346, 2, 64,   6.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('c3-m33-bn1',    4097,   33, 2, 64,   6.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('c3-full-trunc',17515,  346, 2, 64, 100.0, 'f16', 0, 'plain',   4, 1, 1, None),
    ('c3-nohit',     17515,  346, 2, 64,   6.0, 'f16', 0, 'near',  400, 1, 1, 0),
    ('c3-r0',        17515,  346, 2, 64,   0.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('c3-ignsame',    1600, 1600, 2, 64,   6.0, 'f16', 1, 'same',  400, 1, 1, None),
    ('k-minus-1',     1200,    8, 2, 64,   6.0, 'f16', 0, 'near',  400, 1, 1, 63),
    ('k-exact',       1200,    8, 2, 64,   6.0, 'f16', 0, 'near',  400, 1, 1, 64),
    ('k-plus-1',      1200,    8, 2, 64,   6.0, 'f16', 0, 'near',  400, 1, 1, 65),
    ('x1-d3k8-f32',   4097,   75, 3,  8,   6.0, 'f32', 0, 'plain', 400, 1, 1, None),
    ('x2-d2k8-f32-bx', 512,  512, 2,  8,   6.0, 'f32', 0, 'plain', 400, 2, 2, None),
    ('x4-d2k64-f32',  4096, 1600, 2, 64,   6.0, 'f32', 0, 'plain', 400, 1, 1, None),
    ('x5-d3k64-f16',  4096, 1600, 3, 64,   6.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('x6-d2k8-f32',   4096, 1600, 2,  8,   6.0, 'f32', 0, 'plain', 400, 1, 1, None),
    ('x7-d3k8-f16',   4097,   75, 3,  8,   6.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('x8-d2k8-f16-by', 512,  512, 2,  8,   6.0, 'f16', 0, 'plain', 400, 1, 2, None),
    ('g1-k32-f16',    4096, 1600, 2, 32,   6.0, 'f16', 0, 'plain', 400, 1, 1, None),
    ('g2-k64-f16-bx', 4096, 1600, 2, 64,   6.0, 'f16', 0, 'plain', 400, 2, 1, None),
]


def parse_c3(err):
    out = {}
    for ln in (err or '').split('\n'):
        if ln.startswith('C3THIN '):
            for it in ln[len('C3THIN '):].split():
                kv = it.split('=')
                if len(kv) == 2:
                    out[kv[0]] = int(kv[1])
        elif ln.startswith('C3THIN_CORE'):
            out['core'] = ln[len('C3THIN_CORE'):].strip()
    return out


def main():
    print('=' * 118)
    print('[v2440-c3thin] 探针：与父包 %s 逐字节对拍 + 插桩 + bn=40 逐核 ok' % PARENT)
    print('=' * 118)
    exP = build(PARENT, 'A', False)
    exC = build(CHILD, 'B', True)
    print('  编译 OK  A=%s  B=%s' % (os.path.basename(exP), os.path.basename(exC)))
    bad = 0
    for (name, n, m, d, k, r, dt, ign, mode, half, bx, by, near) in CASES:
        if mode == 'near':
            _, c = mk_near(name, n, m, d, near, r, k, dt)
        else:
            seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
            _, c = ab.case_of(name, n, m, d, k, r, ign=bool(ign), dtype=dt, seed=seed,
                              nohit=(mode == 'nohit'), same=(mode == 'same'), bx=bx, by=by, half=half)
        print('')
        print('-- %-15s n=%-6d m=%-5d D=%d k=%-3d %-3s%s%s%s bx=%d by=%d r=%g half=%d'
              % (name, n, m, d, k, dt, ' ign' if ign else '', ' same' if mode == 'same' else '',
                 ' ' + mode if mode not in ('plain',) else '', bx, by, r, half))
        for bn in (40, 1):
            rP, eP = ab.run(exP, c, os.path.join(OUTD, '%s.%s.%d.A.txt' % (CHILD, name, bn)), bn)
            rC, eC = ab.run(exC, c, os.path.join(OUTD, '%s.%s.%d.B.txt' % (CHILD, name, bn)), bn)
            st = parse_c3(eC)
            if rP is None or rC is None:
                print('   bn=%-2d 运行失败 A=%s B=%s' % (bn, (eP or '')[-110:], (eC or '')[-110:]))
                bad += 1
                continue
            okb = (rP == rC)
            if not okb:
                bad += 1
            print('   bn=%-2d A==B:%-5s | launch=%-3d uend=%-6d blk=%-5d qpairs=%-6d hits=%-6d cores_ok=%-3d sum_nq=%-5d'
                  % (bn, okb, st.get('launch', 0), st.get('uend', 0), st.get('blk', 0),
                     st.get('qpairs', 0), st.get('hits', 0), st.get('cores_ok', 0), st.get('sum_nq', 0)))
            if name == 'c3-real-h49' and bn == 40:
                print('        逐核 ok/nq: %s' % st.get('core', '(无)'))
                if st.get('launch', 0) != 40 or st.get('cores_ok', 0) != 40:
                    print('        !! 40 核没有全进新臂')
                    bad += 1
                if st.get('sum_nq', 0) != m:
                    print('        !! Σnq=%d != m=%d' % (st.get('sum_nq', 0), m))
                    bad += 1
            if name[0] in 'xg' and st.get('launch', 0) != 0:
                print('        !! 该形状本不该进新臂，却 launch=%d' % st['launch'])
                bad += 1
    print('')
    print('RESULT: %s   (%d 处不合格)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
