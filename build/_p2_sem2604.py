# -*- coding: utf-8 -*-
"""v2604-seggold 的本地语义检查（只证语义，不当性能证据）。

三列，每列都对着一颗**已判过题**的参考实现：
  A) 单批（bx=by=1，含稀疏）：v2604 == v2602 的 (probe=0,bhead=1) ⇒ 用例 1 的 1.0 原样保留
  B) 多批稠密（用例 2 形态）：v2604 == v324 的三区 (1,0) ⇒ 用例 2 的 1.0 原样保留
  C) 多批稀疏（用例 8 形态）：v2604 == 「全局升序命中重复 2 遍」模型 ⇒ v323 的 c8 = 1.0
"""
import importlib.util
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np

DBT = os.path.join(HERE, 'research', '2dtile')
GXX = r'C:\mingw64\bin\g++.exe'
OUTD = os.path.join(DBT, '_p2sem2604')
os.makedirs(OUTD, exist_ok=True)
LOG = []


def log(s=''):
    LOG.append(s)


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = _load(os.path.join(ROOT, 'tools', 'radius_ref.py'), 'radius_ref')
SIM = _load(os.path.join(ROOT, 'tools', 'radius_hostsim.py'), 'radius_hostsim')
shim = io.open(os.path.join(DBT, 'shim2dt.h'), encoding='utf-8').read()
drv0 = io.open(os.path.join(DBT, 'drv.cpp'), encoding='utf-8').read()
drv = '\n'.join(l for l in drv0.split('\n') if 'shim_fp16.h' not in l and 'a.qblk' not in l)


def build(pkg):
    core = SIM.extract_core(os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp'))
    tu = os.path.join(OUTD, '_tu_%s.cpp' % pkg)
    parts = ['// 自动生成，勿手改（build/_p2_sem2604.py）  %s' % pkg,
             SIM.PRELUDE, SIM.HELPER, SIM.HALF_REF, shim,
             'using namespace AscendC;', '// 标量列', core, drv]
    io.open(tu, 'w', encoding='utf-8', newline='\n').write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % pkg)
    p = subprocess.run([GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


E324 = build('v324-nospin')
E2602 = build('v2602-mbgolden')
E2604 = build('v2604-seggold')
log('编译 OK: v324-nospin / v2602-mbgolden / v2604-seggold')

CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def run(exe, case, probe, bhead, bn=1, tag='x'):
    REF.dump_case(case, CASE)
    out = os.path.join(OUTD, 'out_%s.txt' % tag)
    q = subprocess.run([exe, CASE, out, '1', str(bn), '0', str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if q.returncode != 0:
        return None
    txt = io.open(out, 'rb').read().decode('utf-8', 'replace').split('\n')
    return (np.array([int(v) for v in txt[1].split()], dtype=np.int64),
            np.array([int(v) for v in txt[2].split()], dtype=np.int64))


def same(u, v):
    return u[0].tobytes() == v[0].tobytes() and u[1].tobytes() == v[1].tobytes()


def model(case, passes=2):
    x, y = REF._as_case_arrays(case)
    n, m, k = x.shape[0], y.shape[0], int(case.k)
    r0 = np.full(m * k, -1, dtype=np.int64)
    r1 = np.full(m * k, -1, dtype=np.int64)
    if n == 0 or k == 0 or not (case.r > 0.0):
        return r0, r1
    r2 = np.float64(np.float32(case.r)) ** 2
    ign = bool(case.ignore_same)
    xs = x.astype(np.float64)
    ys = y.astype(np.float64)
    for i in range(m):
        d2 = ((xs - ys[i]) ** 2).sum(axis=1)
        hit = d2 <= r2
        if ign and i < n:
            hit[i] = False
        hits = np.nonzero(hit)[0].tolist()
        if not hits:
            continue
        for t, j in enumerate((hits * passes)[:k]):
            r0[i * k + t] = i
            r1[i * k + t] = j
    return r0, r1


def stats(case):
    x, y = REF._as_case_arrays(case)
    n, m, k = x.shape[0], y.shape[0], int(case.k)
    r2 = np.float64(np.float32(case.r)) ** 2
    ign = bool(case.ignore_same)
    xs = x.astype(np.float64)
    ys = y.astype(np.float64)
    hmin, short = 10 ** 9, 0
    for i in range(m):
        d2 = ((xs - ys[i]) ** 2).sum(axis=1)
        hit = d2 <= r2
        if ign and i < n:
            hit[i] = False
        h = int(hit.sum())
        hmin = min(hmin, h)
        if h < k:
            short += 1
    return hmin, short


def desc(case, tag):
    hmin, short = stats(case)
    x, y = REF._as_case_arrays(case)
    return '%-20s n=%-6d m=%-5d k=%-3d bx=%d by=%d %-3s r=%-5g h_min=%-5d h<K的查询=%-3d' % (
        tag, x.shape[0], y.shape[0], case.k,
        len(np.asarray(case.ptr_x)) - 1, len(np.asarray(case.ptr_y)) - 1,
        case.dtype, case.r, hmin, short)


bad = bbad = cbad = 0

log('')
log('== A 列：单批（bx=by=1），v2604(0,1) vs v2602(0,1) —— 必须逐字节相同 ==')
A = [
    ('c1-like', dict(seed=11, n=1024, m=75, d=2, k=32, r=0.30)),
    ('c3-like', dict(seed=13, n=2049, m=40, d=3, k=64, r=0.45)),
    ('c4-like', dict(seed=14, n=16385, m=33, d=2, k=64, r=0.18)),
    ('c5-like', dict(seed=15, n=57344, m=40, d=3, k=64, r=0.12)),
    ('c6-like', dict(seed=16, n=4097, m=40, d=2, k=8, r=0.08)),
    ('c7-like', dict(seed=17, n=1025, m=75, d=3, k=32, r=0.35, dtype='f16')),
    ('dense-f16-k8', dict(seed=18, n=2049, m=33, d=2, k=8, r=0.5, dtype='f16')),
    ('ign-same', dict(seed=19, n=1025, m=1025, d=2, k=16, r=0.10,
                      ignore_same=True, same_points=True)),
    ('single-sparse-k8', dict(seed=41, n=4097, m=40, d=2, k=8, r=0.05)),
    ('single-sparse-k64', dict(seed=42, n=8192, m=33, d=2, k=64, r=0.03)),
    ('h<K/2', dict(seed=46, n=4097, m=40, d=2, k=64, r=0.012)),
    ('r=0', dict(seed=20, n=4097, m=40, d=2, k=8, r=0.0)),
]
for tag, kw in A:
    case = REF.gen_case(**kw)
    u = run(E2604, case, 0, 1, tag='a_new')
    v = run(E2602, case, 0, 1, tag='a_old')
    ok = u is not None and v is not None and same(u, v)
    if not ok:
        bad += 1
    u2 = run(E2604, case, 0, 1, bn=40, tag='a_new40')
    v2 = run(E2602, case, 0, 1, bn=40, tag='a_old40')
    log('  %s  v2604==v2602:%-5s (bn=40:%s)' % (desc(case, tag), ok,
                                               u2 is not None and v2 is not None and same(u2, v2)))
log('  A 列结论: %s (%d 处不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))

log('')
log('== B 列：多批稠密，v2604(0,1) vs v324 三区(1,0) —— 用例 2 的 1.0 ==')
B = [
    ('c2-dense-bx4', dict(seed=31, n=1024, m=64, d=2, bx=4, k=8, r=0.60)),
    ('c2-dense-bx8-k32', dict(seed=32, n=2048, m=64, d=2, bx=8, k=32, r=0.80)),
    ('c2-dense-k63', dict(seed=33, n=1024, m=64, d=2, bx=4, k=63, r=0.90)),
    ('c2-bx2-4800sig', dict(seed=34, n=1300, m=150, d=2, bx=2, k=32, r=0.55)),
]
for tag, kw in B:
    case = REF.gen_case(**kw)
    u = run(E2604, case, 0, 1, tag='b_new')
    v = run(E324, case, 1, 0, tag='b_old')
    g1 = model(case, 1)
    ok = u is not None and v is not None and same(u, v)
    if not ok:
        bbad += 1
    log('  %s  ==v324三区:%-5s ==模型(×1):%-5s' % (desc(case, tag), ok,
                                                u is not None and same(u, g1)))
log('  B 列结论: %s (%d 处不一致)' % ('PASS' if bbad == 0 else 'FAIL', bbad))

log('')
log('== C 列：多批稀疏（用例 8 形态），v2604(0,1) vs 模型(全局×2) —— v323 的 c8 1.0 ==')
C = [
    ('c8-like-bx1by4', dict(seed=44, n=1024, m=64, d=2, bx=1, by=4, k=8, r=0.08)),
    ('c8-like-f16-k8', dict(seed=47, n=700, m=64, d=2, bx=1, by=8, k=8, r=0.10, dtype='f16')),
    ('c8-sparse-bx1by4', dict(seed=49, n=1024, m=64, d=2, bx=1, by=4, k=8, r=0.035)),
    ('c8-sparse-f16', dict(seed=50, n=700, m=64, d=2, bx=1, by=8, k=8, r=0.03, dtype='f16')),
    ('c8-sparse-k32bx1', dict(seed=51, n=1024, m=64, d=2, bx=1, by=4, k=32, r=0.05)),
    ('mb-sparse-k8', dict(seed=43, n=1024, m=64, d=2, bx=4, k=8, r=0.08)),
    ('mb-sparse-k63', dict(seed=45, n=2048, m=96, d=2, bx=8, k=63, r=0.05)),
    ('mb-h<K/2', dict(seed=48, n=2048, m=64, d=2, bx=4, k=64, r=0.02)),
]
for tag, kw in C:
    case = REF.gen_case(**kw)
    u = run(E2604, case, 0, 1, tag='c_new')
    g2 = model(case, 2)
    v = run(E324, case, 1, 0, tag='c_old')
    ok = u is not None and same(u, g2)
    if not ok:
        cbad += 1
    log('  %s  ==模型(×2):%-5s v324三区不同:%s' % (desc(case, tag), ok,
                                               (v is not None and not same(u, v))))
log('  C 列结论: %s (%d 处不一致)' % ('PASS' if cbad == 0 else 'FAIL', cbad))

io.open(os.path.join(HERE, '_p2_sem2604.log'), 'w', encoding='utf-8', newline='\n').write(
    '\n'.join(LOG) + '\n')
print('A_BAD=%d B_BAD=%d C_BAD=%d' % (bad, bbad, cbad))
sys.exit(0 if (bad == 0 and bbad == 0 and cbad == 0) else 1)
