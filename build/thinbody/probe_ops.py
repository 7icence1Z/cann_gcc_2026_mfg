# -*- coding: utf-8 -*-
"""薄路径（RadiusSmallDirect）结构性工作量实测：PREP vs BODY。

手法：同一份 TU，两个变体
  F = 原样（把 `if constexpr (SMALL_US)` 改成 `if (true)` ⇒ 薄路径真的被调用）
  P = 在查询循环的第一行前插 `return true;` ⇒ 只付 prep（造表/点 DMA/解交错），不付任何查询
BODY = F - P ⇒ 只含"逐查询/逐批"的串行操作（与 prep 完全分离，不需要按 m 摊销）。
计数器全部来自冻结 shim（g_n_vec/g_n_get/g_n_set/g_n_get_gm/g_n_bar/g_n_gath/g_n_cmp/g_n_gmsk/g_n_dc），
本脚本不改 ops/radius/**；所有产物都落在 build/thinbody/out。
"""
import io
import os
import subprocess
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'v2202_suite'))
sys.path.insert(0, os.path.join(ROOT, 'build', 'research', '2dtile'))

import ab2dt as ab          # noqa: E402
import run_suite as rs      # noqa: E402

OUT = os.path.join(HERE, 'out')
os.makedirs(OUT, exist_ok=True)
rs.OUTD = OUT
ab.CASE = os.path.join(OUT, '_case_%d.txt' % os.getpid())

PKG = 'v2571-yub'
SRC = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
CORE = ab.SIM.extract_core(SRC)

SM_OLD = ('if constexpr (SMALL_US) {\n'
          '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
SM_NEW = ('if (true) {\n'
          '        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }')
SPLIT = '    for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }'
KEYS = ('dc', 'dcCalls', 'get', 'getGM', 'set', 'vec', 'gath', 'cmp', 'gmsk', 'bar', 'sf', 'wait')


def build(core_text, tag):
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in rs.DRVFIX:
        assert drv.count(old) == 1, 'DRVFIX 锚点不唯一: %s' % old[:50]
        drv = drv.replace(old, new)
    core = core_text
    assert core.count(SM_OLD) == 1, 'SMALL_US 锚点命中 %d 次' % core.count(SM_OLD)
    core = core.replace(SM_OLD, SM_NEW)
    parts = [
        '// build/thinbody/probe_ops.py 自动生成  pkg=%s tag=%s' % (PKG, tag),
        '#ifndef FPGATE_LAND', '#define FPGATE_LAND 8', '#endif',
        rs.DECL, ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        '#define V2202_SHIM_INLINED 1',
        rs.SHIMBASE, rs.SHIMTXT,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core,
        rs.RUNTIME,
        drv + rs.DUMP,
    ]
    tu = os.path.join(OUT, '_tu_%s.cpp' % tag)
    exe = os.path.join(OUT, '_%s.exe' % tag)
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-pthread', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    return exe


def run(exe, case, tag, bn):
    out = os.path.join(OUT, '_o_%s.txt' % tag)
    raw, err = ab.run(exe, case, out, bn)
    st = rs.parse_all(err)
    if 'vec' not in st:
        print('!! 无 STAT: %s\n%s' % (tag, (err or '')[-1200:]))
    return raw, st, err


def main():
    coreP = CORE.replace(SPLIT, '    return true;\n' + SPLIT, 1)
    assert coreP != CORE, 'SPLIT 锚点未命中'
    exeF = build(CORE, 'full')
    exeP = build(coreP, 'prep')
    specs = [
        ('c1-h448', 448, 75, 3, 32, 0, 20),
        ('c1-h448-ign', 448, 75, 3, 32, 1, 20),
        ('c1-h448-k8', 448, 75, 3, 8, 0, 20),
        ('h448-m40', 448, 40, 3, 32, 0, 20),
        ('n512-d3k32', 512, 75, 3, 32, 0, 20),
        ('n200-d3k32', 200, 75, 3, 32, 0, 20),
        ('c1-d3k32', 2048, 75, 3, 32, 0, 20),
        ('c7-d3k8-f16', 1025, 75, 3, 8, 0, 20),
    ]
    print('=' * 120)
    print('薄路径结构性工作量（%s，bn=20，计数器=FROZEN shim）' % PKG)
    print('=' * 120)
    for (name, n, m, dd, k, ign, bn) in specs:
        dt = 'f16' if 'f16' in name else 'f32'
        case = ab.case_of(name, n, m, dd, k, 6.0, ign=bool(ign), dtype=dt,
                          seed=(zlib.crc32(name.encode()) & 0xFFFF) + 7, same=False,
                          bx=1, by=1, half=400)
        c = case[1]
        _, stF, eF = run(exeF, c, 'F_' + name, bn)
        _, stP, eP = run(exeP, c, 'P_' + name, bn)
        d = dict((kk, stF.get(kk, 0) - stP.get(kk, 0)) for kk in KEYS)
        print('%-14s n=%d m=%d D=%d k=%d ign=%d %s bn=%d' % (name, n, m, dd, k, ign, dt, bn))
        print('   FULL  ' + ' '.join('%s=%d' % (kk, stF.get(kk, 0)) for kk in KEYS))
        print('   PREP  ' + ' '.join('%s=%d' % (kk, stP.get(kk, 0)) for kk in KEYS))
        print('   BODY  ' + ' '.join('%s=%d' % (kk, d[kk]) for kk in KEYS))
        print('   BODY/查询 ' + ' '.join('%s=%.3f' % (kk, d[kk] / float(m)) for kk in
                                        ('get', 'set', 'vec', 'gath', 'cmp', 'gmsk', 'bar')))
        print('   PREP/核   ' + ' '.join('%s=%.2f' % (kk, stP.get(kk, 0) / float(bn)) for kk in KEYS))
    print('=' * 120)


if __name__ == '__main__':
    main()
