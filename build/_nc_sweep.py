# -*- coding: utf-8 -*-
"""nc 扫描（离屏、真语义 shim）：判题密度下比较 nc ∈ {40,80,160,320} 的总成本。

成本模型（只有两段，循环里都是 6 条向量指令 / 对，按 0.156 cycle/元素 = 0.94 cycle/对/指令组）：
    滤波（每格把全量 n 扫一遍）：  pass · n · 0.94
    精确复核（每查询扫本格候选）：  Σpairs · 0.94     （pairs = Σ nq×used）
⇒ W = 上面两段之和；每核 = W/40；每查询 = W/m。

判题形状（AGENTS §0.3 已测分箱）：
  c4 n∈[16384,24576) D=2 fp32 k=64；由 t=639.572 µs / F=1968 cycle 反解 m_core≈585 ⇒ m≈23400
  c5 n≈61440 D=3 fp16 k=64 m≈5100（AGENTS 实测）
密度标定：`cloud` 域 [-200,200]/0.5 步；D=2 命中率 ≈ πr²/160000 ⇒ r=87.4 ⇒ 15%。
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

PKG = 'v870-slim-mech'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_nc_sweep')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

GLOB = ('\nlong long G_pass=0,G_rows=0,G_exact=0,G_nq=0,G_used=0,G_pairs=0;\n'
        'struct _NcPrinter { ~_NcPrinter(){\n'
        '  fprintf(stderr, "[NC] pass=%lld rows=%lld exact=%lld nq=%lld used=%lld pairs=%lld\\n",'
        'G_pass,G_rows,G_exact,G_nq,G_used,G_pairs); } } _nc_printer_instance;\n')

# nc -> (w0, w1, w2) for DD=2 / DD=3，全部 ≤16
W2 = {40: (8, 5, 1), 80: (16, 5, 1), 160: (16, 10, 1), 320: (16, 10, 2)}
W3 = {40: (5, 4, 2), 80: (5, 4, 4), 160: (5, 4, 8), 320: (8, 5, 8)}

A_NC = 'const int nc = (a.n > 32768) ? 40 : 80;'
A_D3 = 'if (DD == 3) { width[0]=5; width[1]=4; width[2]=(nc==40)?2:4; }'
A_D2 = 'else         { width[0]=(nc==40)?8:16; width[1]=5; width[2]=1; }'


def patch(core, nc, dd):
    assert core.count(A_NC) == 1
    core = core.replace(A_NC, 'const int nc = %d;' % nc)
    w = (W3 if dd == 3 else W2)[nc]
    assert core.count(A_D3) == 1 and core.count(A_D2) == 1
    core = core.replace(A_D3, 'if (DD == 3) { width[0]=%d; width[1]=%d; width[2]=%d; }' % w)
    core = core.replace(A_D2, 'else         { width[0]=%d; width[1]=%d; width[2]=%d; }' % w)
    return core


def instrument(core):
    a1 = 'for (int st=0; st<a.n; st+=u.slab) {'
    core = core.replace(a1, 'G_pass++; ' + a1)
    a2 = 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }'
    core = core.replace(a2, 'G_exact++; G_nq+=nq; G_used+=used; G_pairs+=(long long)nq*(long long)used; ' + a2)
    a3 = 'for (int first=0; first<size; first+=512) {'
    core = core.replace(a3, 'G_rows+=size; ' + a3)
    return core


def compose(nc, dd, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(patch(ab.SIM.extract_core(KERNEL), nc, dd))
    parts = ['// nc sweep %s %s' % (PKG, tag), ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
             shim, 'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', GLOB, core, drv]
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


SHAPES = [
    # name        n      m      d  k   r      dtype
    ('c4', 20480, 23400, 2, 64, 87.4, 'f32'),
    ('c5', 61440, 5100, 3, 64, 131.8, 'f16'),
]
NCS = {2: [40, 80, 160, 320], 3: [40, 80, 160, 320]}

for (name, n, m, d, k, r, dt) in SHAPES:
    print('== %s  n=%d m=%d D=%d k=%d r=%.1f %s ==' % (name, n, m, d, k, r, dt))
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, same=False, half=400)
    for nc in NCS[d]:
        try:
            exe = compose(nc, d, '%s_%d' % (name, nc))
        except SystemExit as e:
            print('  nc=%-4d 编译失败: %s' % (nc, e))
            continue
        o = os.path.join(OUTD, '%s_%d.txt' % (name, nc))
        r1, e1 = ab.run(exe, c, o, 1)
        line = [l for l in (e1 or '').split('\n') if '[NC]' in l]
        if not line:
            print('  nc=%-4d 无计数（可能 fail-closed 未进臂）' % nc)
            continue
        kv = dict(p.split('=') for p in line[0].split('[NC]')[1].split())
        P, rows, ex, nq, used, pairs = (int(kv[t]) for t in
                                       ('pass', 'rows', 'exact', 'nq', 'used', 'pairs'))
        filt = P * n * 0.94
        exact = pairs * 0.94
        W = filt + exact
        print('  nc=%-4d pass=%-4d exact=%-4d 每查询候选=%6.1f | 滤波 %9.3e 精确 %9.3e 合计 %9.3e cyc'
              ' | 每查询 %6.0f cyc' % (nc, P, ex, pairs / max(m, 1), filt, exact, W, W / m))
    print('')
