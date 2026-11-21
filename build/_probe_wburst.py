# -*- coding: utf-8 -*-
"""写端攒批（burst sink）在**给定形状上到底有没有被打开**，以及**哪条臂在跑**——本地真跑探针。

为什么必须做：`bs = wOK && (nslot <= WSLOT) && ...` 是**运行时**布尔，`_suite_vec` 只比语义不读它，
而判题机只给整格 µs。`v514-wburst` 的全部预期都建立在「`bs` 在 c4 档原来是 false、改 QM 后变 true」上，
如果这一点在本地就能证伪，就不该占用那一炮。

做法：借 build/research/2dtile 的脚手架（同一份 shim + drv），把 `RadiusGridScan` 逐行编译起来，
注入几行 stderr（只注入内存 TU，**不改 ops/ 下的文件**）：
  [ARM] shape / F2=? / DENSE=? / GATE   —— 臂选择（判题机给不出的信息）
  [BS]  bs=... nq=... kk=... nslot=...  —— 攒批闸的实际取值
用例按 **每核** 口径给（`bn=1`、`m=650`），因为 `bs` 里的 `nq` 是「本核一轮的查询数」。

用法：
    python -X utf8 -B build/_probe_wburst.py [包名 ...]
不给包名默认比较 v511-f2cast（现任纪录，基线）与 v514-wburst（候选）。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

GXX = ab.GXX
SHIM = ab.SHIM
DRV = ab.DRV
OUTD = os.path.join(HERE, 'research', '2dtile', '_wbout')
os.makedirs(OUTD, exist_ok=True)

ANCHOR = '        for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {'
INJECT = (
    '        fprintf(stderr, "[BS] bs=%d nq=%lld kk=%lld nslot=%lld QM=%lld NB=%lld wOK=%d\\n",'
    ' (int)bs, (long long)nq, (long long)kk, (long long)nslot, (long long)QM, (long long)NB, (int)wOK);\n'
    + ANCHOR)

A_F2 = '        if (RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
A_F2_NEW = ('        { const bool _f2 = RadiusBucketScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'
            ' fprintf(stderr, "[ARM] F2=%d\\n", (int)_f2); if (_f2) { return; } }')
A_GR = '            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
A_GR_NEW = ('            { const bool _gd = RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1);'
            ' fprintf(stderr, "[ARM] DENSE=%d\\n", (int)_gd); if (_gd) { return; } }')
A_VG = '        RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'
A_VG_NEW = '        fprintf(stderr, "[ARM] GATE\\n"); RadiusVecGateScan<DD>(a, qs0, qs1, a0, b0, a1, b1);'
A_F2B = '        sk.u0 = LocalTensor<int64_t>(TPosition::VECCALC, oW0, (uint32_t)F2_WSLOT);'
A_F2B_NEW = (A_F2B + '\n'
             '        fprintf(stderr, "[F2B] nq=%lld kk=%lld nslot=%lld ns=%lld nblk=%lld n=%lld\\n",'
             ' (long long)nq, (long long)kk, (long long)nslot, (long long)ns, (long long)nblk, (long long)n);')
A_RR = '    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {'
A_RR_NEW = ('    fprintf(stderr, "[ARM] shape n=%lld k=%lld seg=%d bx=%lld DD=%d FP16=%d\\n",'
            ' (long long)a.n, (long long)a.k, (int)a.seg, (long long)a.bx, DD, (int)FP16);\n'
            '    if (!FP16 && (!a.seg || a.bx == 1) && a.n >= 256) {')

# (名字, n, m, d, k, r, bx, by, dtype)   —— m 是**每核**查询数（bn=1）
CASES = [
    ('c4lik-n1024-k64', 1024, 650, 2, 64, 6.0, 1, 1, 'f32'),
    ('c4lik-n2048-k64', 2048, 650, 2, 64, 6.0, 1, 1, 'f32'),
    ('c6lik-n2048-k32', 2048, 650, 2, 32, 6.0, 1, 1, 'f32'),
    ('c3lik-n2048-k64-d3f16', 2048, 650, 3, 64, 6.0, 1, 1, 'f16'),
    ('smallm-n2048-k64', 2048, 40, 2, 64, 6.0, 1, 1, 'f32'),
]


def compose(pkg, vec, probe):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    with io.open(SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    assert 'RadiusGridScan' in core, 'CORE 段里没有 RadiusGridScan？抽取失败'
    if probe:
        assert core.count(ANCHOR) == 1, '注入点不唯一: %d' % core.count(ANCHOR)
        core = core.replace(ANCHOR, INJECT, 1)
        for old, new in ((A_F2, A_F2_NEW), (A_GR, A_GR_NEW), (A_VG, A_VG_NEW), (A_RR, A_RR_NEW), (A_F2B, A_F2B_NEW)):
            assert core.count(old) == 1, '注入点不唯一: %s' % old[:40]
            core = core.replace(old, new, 1)
    parts = [
        '// 自动生成，勿手改（build/_probe_wburst.py）  %s' % pkg,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// 不定义 RADIUS_HAVE_VEC',
        core, drv,
    ]
    tag = '%s_%s' % (pkg, 'P' if probe else ('B' if vec else 'A'))
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def main(argv):
    pkgs = argv[1:] or ['v511-f2cast', 'v514-wburst']
    for pkg in pkgs:
        print('== %s ==' % pkg)
        exA = compose(pkg, False, False)
        exB = compose(pkg, True, False)
        exP = compose(pkg, True, True)
        for (name, n, m, d, k, r, bx, by, dt) in CASES:
            _nm, c = ab.case_of(name, n, m, d, k, r, bx=bx, by=by, seed=903, dtype=dt)
            oA = os.path.join(OUTD, '%s.%s.A.txt' % (pkg, name))
            oB = os.path.join(OUTD, '%s.%s.B.txt' % (pkg, name))
            oP = os.path.join(OUTD, '%s.%s.P.txt' % (pkg, name))
            rA, eA = ab.run(exA, c, oA, 1)
            rB, eB = ab.run(exB, c, oB, 1)
            rP, eP = ab.run(exP, c, oP, 1)
            if rA is None or rB is None or rP is None:
                print('  %-22s 运行失败 A=%s B=%s P=%s' % (name, eA, eB, eP))
                continue
            same = (rA == rB)
            txt = (eP or '').split('\n')
            lines = [l for l in txt if l.startswith('[BS]')]
            arms = [l for l in txt if l.startswith('[ARM]') or l.startswith('[F2B]')]
            nbs = sum(1 for l in lines if 'bs=1' in l)
            print('  %-22s A==B:%-5s  [BS] 行数=%-4d bs=1:%-4d' % (name, same, len(lines), nbs))
            for l in arms[:10]:
                print('       ' + l)
            if lines:
                print('       ' + lines[0])
            if not same:
                print('       !! A/B 不一致 ⇒ 语义被改写')
        print('')
    return 0


sys.exit(main(sys.argv))
