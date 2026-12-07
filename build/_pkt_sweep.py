# -*- coding: utf-8 -*-
"""packet / slab 扫描：判题密度下直接量出「每查询候选对数」，即 ms 三格的唯一成本项。

背景（`build/_nc_sweep.py` 已测）：c4 精确项占 W 的 97%，且每查询成本 ≈ pairs × 0.94 cycle，
pairs(2048) ≈ 2258 ⇒ 2123 cycle，对上实测 F ≈ 1968。所以**压 pairs 就等于压 ms 三格的时间**。

物理：`used` 按 slab(2048 点) 的候选产出量阶跃增长，15% 密度 ⇒ 每 slab 约 +307 个候选
⇒ flush 粒度是 307，不是 packet 本身。要凑满 k=64 个命中需要 64/0.15 ≈ 427 个候选 ⇒ 至少 2 个 slab。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v870-slim-mech'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_pkt_sweep')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

GLOB = ('\nlong long G_pass=0,G_rows=0,G_exact=0,G_nq=0,G_used=0,G_pairs=0;\n'
        'struct _PktPrinter { ~_PktPrinter(){\n'
        '  fprintf(stderr, "[PKT] pass=%lld rows=%lld exact=%lld nq=%lld used=%lld pairs=%lld\\n",'
        'G_pass,G_rows,G_exact,G_nq,G_used,G_pairs); } } _pkt_printer_instance;\n')

A_STRUCT = 'static constexpr int slab = 2048, packet = 2048, capacity = packet + slab;'


def patch(core, slab, packet):
    assert core.count(A_STRUCT) == 1, core.count(A_STRUCT)
    return core.replace(A_STRUCT,
                        'static constexpr int slab = %d, packet = %d, capacity = packet + slab;'
                        % (slab, packet))


def instrument(core):
    for a in ('for (int st=0; st<a.n; st+=u.slab) {',
              'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }',
              'for (int first=0; first<size; first+=512) {'):
        assert core.count(a) == 1, a
    core = core.replace('for (int st=0; st<a.n; st+=u.slab) {',
                        'G_pass++; for (int st=0; st<a.n; st+=u.slab) {')
    core = core.replace('if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }',
                        'G_exact++; G_nq+=nq; G_used+=used; G_pairs+=(long long)nq*(long long)used;'
                        ' if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }')
    core = core.replace('for (int first=0; first<size; first+=512) {',
                        'G_rows+=size; for (int first=0; first<size; first+=512) {')
    return core


def compose(slab, packet, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(patch(ab.SIM.extract_core(KERNEL), slab, packet))
    parts = ['// pkt sweep %s slab=%d packet=%d' % (PKG, slab, packet),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', GLOB, core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败 %s' % tag)
    return exe


SHAPES = [('c4', 20480, 23400, 2, 64, 87.4, 'f32'), ('c5', 61440, 5100, 3, 64, 131.8, 'f16')]
#            slab  packet
CANDS = [(2048, 2048), (2048, 512), (2048, 256), (1024, 512), (512, 512), (512, 128)]

for (name, n, m, d, k, r, dt) in SHAPES:
    print('== %s n=%d m=%d D=%d r=%.1f %s ==' % (name, n, m, d, r, dt))
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, same=False, half=400)
    best = None
    for slab, packet in CANDS:
        tag = '%s_s%d_p%d' % (name, slab, packet)
        try:
            exe = compose(slab, packet, tag)
        except SystemExit as e:
            print('  slab=%-5d packet=%-5d 编译失败 %s' % (slab, packet, e))
            continue
        o = os.path.join(OUTD, '%s.txt' % tag)
        r1, e1 = ab.run(exe, c, o, 1)
        line = [l for l in (e1 or '').split('\n') if '[PKT]' in l]
        if not line:
            print('  slab=%-5d packet=%-5d 无计数' % (slab, packet))
            continue
        kv = dict(p.split('=') for p in line[0].split('[PKT]')[1].split())
        P, ex, pairs = int(kv['pass']), int(kv['exact']), int(kv['pairs'])
        per = pairs / max(m, 1)
        W = P * n * 0.94 + pairs * 0.94
        print('  slab=%-5d packet=%-5d pass=%-4d exact=%-4d 每查询候选=%7.1f'
              ' → 每查询 %6.0f cyc' % (slab, packet, P, ex, per, W / m))
        if best is None or W < best[0]:
            best = (W, slab, packet)
    print('  ⇒ 最优 slab=%d packet=%d（每查询 %.0f cyc）\n' % (best[1], best[2], best[0] / m))
