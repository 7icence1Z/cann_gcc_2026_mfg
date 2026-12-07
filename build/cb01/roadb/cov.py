# -*- coding: utf-8 -*-
"""v1630-fullseg 机制执行计数（AGENTS §9 ⑳：新分支必须有插桩执行计数，只报"门禁全绿"不合格）。

做法（照 build/cb01/planA/cov.py 的口径）：**不改 ops/ 一个字节**，只在本脚本里把内核文本
读进内存、注入两处 `fprintf`，写盘只写本目录 `_cov/`：

  [FS]   → 全命中段快通道被执行的次数（一条 = 一段 32 lane 走了"直接按序写"）
  [CORE] → 每个核进 `RadiusGridScan` 时的 (qs0, qs1) ⇒ 用于 Σnq == m 与每核 ok 计数

两列：A = 未注入 + 不定义 RADIUS_HAVE_VEC（出厂标量链）；B = 注入 + 向量臂。
判据：① A==B 逐字节相同（注入不改变语义）；② 报 [FS] 次数与 Σ(qs1-qs0) == m。

用法： python -X utf8 -B build/cb01/roadb/cov.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1630-fullseg'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, '_cov')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

ANCH_FS = 'if (mw == 0xFFFFFFFFu) {'
ANCH_Q = 'const int64_t QM  = GRID_QMAX;'

P_FS = ('        fprintf(stderr, "FS %lld %lld %d %lld\\n", (long long)qi, '
        '(long long)nbase, (int)s, (long long)cntq);')
P_CD = ('    fprintf(stderr, "CORE %lld %lld\\n", (long long)qs0, (long long)qs1);')


def patch(core):
    out, nfs, nq = [], 0, 0
    for ln in core.split('\n'):
        out.append(ln)
        if ln.strip() == ANCH_FS:
            out.append(P_FS)
            nfs += 1
        if ANCH_Q in ln:
            out.append(P_CD)
            nq += 1
    assert nfs == 1, 'FS 锚点数 = %d（应为 1）' % nfs
    assert nq == 1, 'CORE 锚点数 = %d（应为 1）' % nq
    return '\n'.join(out)


def compose(vec, tag, core):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = ['// 自动生成，勿手改（build/cb01/roadb/cov.py）  %s  %s' % (PKG, tag),
             '#include <cstdio>', ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;',
             '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
             core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: ' + tag)
    return exe


# fixture：n=8192（c6 的 n 上界）、k=16（c6 的 k）、d=2、f32；m 两个档
#   half=4  + r=100 ⇒ 点全部落在 [-4,4] ⇒ **每一个点都是命中** ⇒ 32 lane 段全 1（快通道必开）
#   half=400 + r=6.0 ⇒ 单点命中率 ≈ 7e-4 ⇒ 一段全 1 的概率 ≈ 0（快通道必关）
#   half=4  + r=2.0 ⇒ 中间档
PROBES = [
    ('c6n8192-r100-fullk',  8192, 1301,  2, 16, 100.0, 'f32', False, False, 4,   [1, 40]),
    ('c6n8192-r100-ign',    8192, 8192,  2, 16, 100.0, 'f32', True,  True,  4,   [40]),
    ('c6n8192-r2-mid',      8192, 1301,  2, 16, 2.0,   'f32', False, False, 4,   [40]),
    ('c6n8192-r6-sparse',   8192, 1301,  2, 16, 6.0,   'f32', False, False, 400, [40]),
    ('c6n8192-r100-judgeM', 8192, 52028, 2, 16, 100.0, 'f32', False, False, 4,   [40]),
]


def main():
    core = ab.SIM.extract_core(KERNEL)
    exA = compose(False, 'A', core)
    exB = compose(True, 'B', patch(core))
    print('== v1630-fullseg 机制执行计数（[FS] = 全命中段快通道，[CORE] = 每核查询区间）==')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bns) in PROBES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        for bn in bns:
            oA = os.path.join(OUTD, '%s.bn%d.A.txt' % (name, bn))
            oB = os.path.join(OUTD, '%s.bn%d.B.txt' % (name, bn))
            rA, eA = ab.run(exA, c, oA, bn)
            rB, eB = ab.run(exB, c, oB, bn)
            if rA is None or rB is None:
                print('  %-22s bn=%-2d 运行失败 A=%s B=%s' % (name, bn, eA[:120], eB[:120]))
                bad += 1
                continue
            fs = [l for l in eB.split('\n') if l.startswith('FS ')]
            cr = [l for l in eB.split('\n') if l.startswith('CORE ')]
            qs = [int(l.split()[1]) for l in cr]
            qe = [int(l.split()[2]) for l in cr]
            snq = sum(b - a for a, b in zip(qs, qe))
            qhit = len(set(l.split()[1] for l in fs))     # 至少走一次快通道的查询数
            print('  %-22s bn=%-2d A==B:%-5s 核数=%-3d Σnq=%-6d m=%-6d 快通道段数=%-7d '
                  '覆盖查询=%-6d' % (name, bn, rA == rB, len(cr), snq, m, len(fs), qhit))
            if rA != rB:
                bad += 1
    # 根桥上界：n=8192 / NB=512 ⇒ 16 个块；一个查询要收满 k=16 就得看多少块
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
