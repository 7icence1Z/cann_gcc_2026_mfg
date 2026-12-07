# -*- coding: utf-8 -*-
"""把 cells 臂的**结构代价**数出来（不需要真机）：
   G_pass  每核把全量 n 扫了几遍（批次数）
   G_rows  (查询,格) 行数 = 进入组切分的总行数
   G_exact 精确复核调用次数；G_nq/G_used 其 nq 与候选数；G_pairs = Σ nq×used
   G_hits  Σ 每条查询内的命中数（判断 first-K 是否早已满足）
真语义来自 build/research/2dtile/shim2dt.h，这里只加计数器。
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

PKG = sys.argv[1] if len(sys.argv) > 1 else 'v848-clamp-gridpair'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_count_cells')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

GLOB = ('\n// ==== 计数器 ====\n'
        'long long G_pass=0,G_rows=0,G_exact=0,G_nq=0,G_used=0,G_pairs=0,G_hits=0;\n'
        'struct _CntPrinter { ~_CntPrinter(){\n'
        '  fprintf(stderr, "[COUNT] pass=%lld rows=%lld exact=%lld nq=%lld used=%lld pairs=%lld hits=%lld\\n",\n'
        '          G_pass,G_rows,G_exact,G_nq,G_used,G_pairs,G_hits); } } _cnt_printer_instance;\n')


def instrument(core):
    n0 = core
    a1 = 'for (int st=0; st<a.n; st+=u.slab) {'
    assert core.count(a1) == 1, ('A1', core.count(a1))
    core = core.replace(a1, 'G_pass++; ' + a1)
    a2 = 'if (!RadiusCellExact<DD>(a,u,epoch,first,nq,used)) { break; }'
    assert core.count(a2) == 1, ('A2', core.count(a2))
    core = core.replace(a2, 'G_exact++; G_nq+=nq; G_used+=used; G_pairs+=(long long)nq*(long long)used; ' + a2)
    a3 = 'for (int first=0; first<size; first+=512) {'
    assert core.count(a3) == 1, ('A3', core.count(a3))
    core = core.replace(a3, 'G_rows+=size; ' + a3)
    # 单条查询内的命中数：RadiusCellExact 里 GatherMask 的 count 累加处
    import re
    m = re.search(r'nh\s*\+=\s*\(int\)count;', core)
    if m:
        core = core[:m.start()] + 'G_hits += (long long)count; ' + core[m.start():]
        print('  命中计数已插')
    else:
        print('  ⚠ 未找到 nh+=count，命中数不计')
    return core


def compose(tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = instrument(ab.SIM.extract_core(KERNEL))
    parts = ['// count 版 %s %s（build/_count_cells.py 生成，勿手改）' % (PKG, tag),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', GLOB, core, drv]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    return exe


exe = compose('B')
#       name        n      m     d  k   r    dtype
CASES = [
    ('c4like-m6k-r6', 20000, 6000, 2, 64, 6.0, 'f32'),
    ('c4like-m26k-r6', 20000, 26000, 2, 64, 6.0, 'f32'),
    ('c4like-m6k-r2', 20000, 6000, 2, 64, 2.0, 'f32'),
]
for (name, n, m, d, k, r, dt) in CASES:
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed, same=False, half=400)
    o = os.path.join(OUTD, '%s.txt' % name)
    r1, e1 = ab.run(exe, c, o, 1)
    err = (e1 or '')
    line = [l for l in err.split('\n') if '[COUNT]' in l]
    print('%-18s n=%d m=%d  %s' % (name, n, m, line[0].strip() if line else '(无计数)'))
    if line:
        kv = dict(p.split('=') for p in line[0].split('[COUNT]')[1].split())
        P, rows, ex, nq, used, pairs, hits = (int(kv[t]) for t in
                                              ('pass', 'rows', 'exact', 'nq', 'used', 'pairs', 'hits'))
        print('   每查询: 行数=%.1f  精确候选=%.1f  Σ对=%.2e  命中=%.1f'
              % (rows / m, pairs / m, pairs, hits / max(nq, 1)))
        print('   每次 exact: nq=%.1f used=%.1f  ⇒ 候选/查询=%.1f'
              % (nq / max(ex, 1), used / max(ex, 1), (used / max(ex, 1)) / max(nq / max(ex, 1), 1e-9)))
