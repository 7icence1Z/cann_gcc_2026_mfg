# -*- coding: utf-8 -*-
r"""v1870-census 探针驱动（判题拓扑 bn=40）—— 量 `RadiusCellExact` 手里**真实候选 lane 数**。

只跑 vector 列（col=1，`RADIUS_HAVE_VEC 1`），不需要 golden：本脚本只统计探针行，不比数值。
探针行（内核里 `fprintf(stderr, ...)`，只在本机 hostsim 生效）：
  QC   m n k qs0 qs1 nc cap slab          —— 每核一行（qs 区间不相交 ⇒ 用来核 Σnq == m）
  CELL cell nc epoch size                 —— 每（核, 网格）一行：本格枚举出多少条查询
  GR   st len al used                     —— 每次点扫描（slab）一行：累计候选 used
  EX   first nq used al last              —— 每次 `RadiusCellExact` 调用一行：**核心分布**

用法: python -X utf8 -B build\cb01\wroute\census_run.py [case,...]
输出: build\cb01\wroute\census_<case>.txt（原始行 + 汇总）
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'v1870-census'
BN = 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(ROOT, 'build', 'cb01', 'wroute')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_census_case_%d.txt' % os.getpid())

# name                     n      m      d  k    r    dtype half
# ⚠️ half 决定密度：half=400 ⇒ D=3 球内命中 h≈0.03（稀疏，只看盒侧）；half=40 ⇒ h≈35 ≈ 判题 h=37。
CASES = [
    ('c4-m6k-d3-k64',     20000,  6000,  3, 64,  6.0, 'f32', 400),
    ('c4-m24k-d3-k64',    20000, 24000,  3, 64,  6.0, 'f32', 400),
    ('c4-m24k-d2-k64',    20000, 24000,  2, 64,  6.0, 'f32', 400),
    ('c5-f16-d3-k64',     61440,  5100,  3, 64,  6.0, 'f16', 400),
    ('c4-dense-h40',      20000, 24000,  3, 64,  6.0, 'f32', 40),
    ('c5-dense-h60',      61440,  5100,  3, 64,  6.0, 'f16', 60),
]


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/cb01/wroute/census_run.py）  %s bn=%d' % (PKG, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_census_tu.cpp')
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_census.exe')
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败')
    print('  编译 OK: %s' % exe)
    return exe


def pct(v, q):
    if not v:
        return 0
    s = sorted(v)
    i = int(round((len(s) - 1) * q))
    return s[max(0, min(len(s) - 1, i))]


def kv(line, tag):
    d = {}
    for it in line[len(tag):].split():
        k, _, v = it.partition('=')
        d[k] = v
    return d


def analyse(name, err):
    qc = [kv(l, 'QC ') for l in err.split('\n') if l.startswith('QC ')]
    cell = [kv(l, 'CELL ') for l in err.split('\n') if l.startswith('CELL ')]
    gr = [kv(l, 'GR ') for l in err.split('\n') if l.startswith('GR ')]
    ex = [kv(l, 'EX ') for l in err.split('\n') if l.startswith('EX ')]
    if not qc or not ex:
        return None, '探针行缺失 QC=%d EX=%d' % (len(qc), len(ex))
    m = int(qc[0]['m']); n = int(qc[0]['n']); k = int(qc[0]['k'])
    nc = int(qc[0]['nc']); cap = int(qc[0]['cap']); slab = int(qc[0]['slab'])
    ncore = len(qc)
    sumnq = sum(int(x['qs1']) - int(x['qs0']) for x in qc)
    used = [int(x['used']) for x in ex]
    al = [int(x['al']) for x in ex]
    nqex = [int(x['nq']) for x in ex]
    size = [int(x['size']) for x in cell]
    grused = [int(x['used']) for x in gr]
    exlast = sum(1 for x in ex if x['last'] == '1')
    D = 3 if name.endswith('d3-k64') else 2
    ops_ex = 8 + 1 + 1 if D == 3 else 6 + 1 + 1     # D=3: Adds/Mul ×3 + Add ×2 = 8；+CompareScalar+GatherMask
    ops_scan = 14 + 1 + 1 if D == 3 else 10 + 1 + 1  # 盒距 clamp 形式：D=3 ⇒ 4+5+5 = 14；+Adds+CompareScalar
    lane_ex = sum(a * q for a, q in zip(al, nqex))   # 精确段的总 lane·op 量（按 op 计）
    lane_scan = sum(int(x['al']) * ops_scan for x in gr)
    out = []
    out.append('== %s   bn=%d  n=%d m=%d k=%d nc=%d(driver) cap=%d slab=%d  D=%d =='
               % (name, BN, n, m, k, nc, cap, slab, D))
    out.append('核数=%d   Σnq=%d  m=%d  Σnq==m: %s' % (ncore, sumnq, m, sumnq == m))
    out.append('RadiusCellExact 调用次数=%d（end-of-scan=%d / overflow=%d）  每核=%.2f'
               % (len(ex), exlast, len(ex) - exlast, len(ex) / ncore))
    out.append('点扫描 slab 次数=%d  每核=%.2f  （= 每核 ceil(n/slab) × 本核格数）'
               % (len(gr), len(gr) / ncore))
    out.append('每核格数(CELL)=%.2f   每格枚举查询数 size: p10=%d p50=%d p90=%d max=%d'
               % (len(cell) / ncore, pct(size, .1), pct(size, .5), pct(size, .9), max(size)))
    out.append('used（每次 EX 的真实候选 lane）: p10=%d p50=%d p90=%d max=%d  顶到 cap(%d) 的次数=%d'
               % (pct(used, .1), pct(used, .5), pct(used, .9), max(used), cap,
                  sum(1 for u in used if u >= cap)))
    out.append('al=(used+63)&~63: p50=%d p90=%d max=%d' % (pct(al, .5), pct(al, .9), max(al)))
    out.append('EX 的 nq: p50=%d max=%d   GR 的 used: p50=%d max=%d'
               % (pct(nqex, .5), max(nqex), pct(grused, .5), max(grused)))
    out.append('--- 每查询向量指令条数（1 条 = 64 lane）---')
    per_q_lane = lane_ex / float(m)
    ins_ex = ops_ex * per_q_lane / 64.0
    out.append('  Exact 段: Σ(al×nq)/m = %.1f lane/查询 ⇒ %d op × %.1f lane /64 = %.1f 条/查询'
               % (per_q_lane, ops_ex, per_q_lane, ins_ex))
    scan_lane = lane_scan / float(m)
    ins_scan = scan_lane / 64.0
    out.append('  Scan  段: Σ(al×%d)/m = %.1f lane/查询 ⇒ %.1f 条/查询'
               % (ops_scan, scan_lane, ins_scan))
    out.append('  合计 = %.1f 条/查询   Exact 占比 %.0f%%'
               % (ins_ex + ins_scan, 100.0 * ins_ex / max(1e-9, ins_ex + ins_scan)))
    out.append('  单价读法②（FACTS §23：op 价 = 固定 40~190 + lane×0.156）:'
               ' Exact 每查询 %d op、每条 op %.0f lane ⇒ 固定项占 %.0f%%~%.0f%%'
               % (ops_ex, per_q_lane,
                  100.0 * 40 / (40 + per_q_lane * 0.156),
                  100.0 * 190 / (190 + per_q_lane * 0.156)))
    out.append('--- 原始行 ---')
    out.append('# 每核 Σnq 明细：' + ' '.join(str(int(x['qs1']) - int(x['qs0'])) for x in qc))
    out.append('# EX used: ' + ' '.join(str(u) for u in used[:80]) + (' ...' if len(used) > 80 else ''))
    out.append('# EX al  : ' + ' '.join(str(u) for u in al[:80]) + (' ...' if len(al) > 80 else ''))
    return '\n'.join(out), None


def main():
    want = sys.argv[1].split(',') if len(sys.argv) > 1 else None
    exe = compose()
    rc = 0
    for (name, n, m, d, k, r, dt, half) in CASES:
        if want and name not in want:
            continue
        print('== %s （n=%d m=%d D=%d k=%d %s half=%d）...' % (name, n, m, d, k, dt, half))
        _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=7, half=half)
        out_f = os.path.join(OUTD, 'census_%s.out' % name)
        raw, err = ab.run(exe, c, out_f, BN)
        txt, bad = analyse(name, err)
        if bad:
            print('  !! ' + bad)
            rc = 1
            continue
        p = os.path.join(OUTD, 'census_%s.txt' % name)
        with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(txt + '\n')
        print(txt)
        print('  -> %s' % p)
    return rc


sys.exit(main())
