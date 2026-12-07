# -*- coding: utf-8 -*-
"""v2603-globalscan2p 的本地语义检查（只证语义）。

三件事：
  A) 单批稠密（h >= K）：v2603 == v324 的旧参数组 ⇒ 用例 1/3/4/5/6/7 逐字节不动
  B) 多批稠密（用例 2 形态）：v2603 == v324 的三区（probe=1）⇒ 用例 2 逐字节不动
  C) 稀疏：v2603 == 「全局升序扫两遍」模型；单批稀疏时 v2603 != v324（这是本炮要的差别）
另外打印「本批命中数 < K」的查询数，说明每个 fixture 到底落在哪一档。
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
OUTD = os.path.join(DBT, '_p2sem2603')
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
    parts = ['// 自动生成，勿手改（build/_p2_sem2603.py）  %s' % pkg,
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
E2603 = build('v2603-globalscan2p')
log('编译 OK: v324-nospin / v2603-globalscan2p')

CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def run(exe, case, probe, bhead, bn=1, tag='x'):
    REF.dump_case(case, CASE)
    out = os.path.join(OUTD, 'out_%s.txt' % tag)
    q = subprocess.run([exe, CASE, out, '1', str(bn), '0', str(probe), str(bhead)],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if q.returncode != 0:
        return None
    txt = io.open(out, 'rb').read().decode('utf-8', 'replace').split('\n')
    e = int(txt[0])
    return (np.array([int(v) for v in txt[1].split()], dtype=np.int64),
            np.array([int(v) for v in txt[2].split()], dtype=np.int64))


def same(u, v):
    return u[0].tobytes() == v[0].tobytes() and u[1].tobytes() == v[1].tobytes()


def model(case, passes=2):
    """候选 = 全数组升序命中重复 passes 遍，截 K；不足补 (-1,-1)。"""
    x, y = REF._as_case_arrays(case)
    n, m, k = x.shape[0], y.shape[0], int(case.k)
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx, by = (px.size - 1) if px.size > 1 else 1, (py.size - 1) if py.size > 1 else 1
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
        cand = (hits * passes)[:k]
        for t, j in enumerate(cand):
            r0[i * k + t] = i
            r1[i * k + t] = j
    return r0, r1


def stats(case):
    """每查询的全局命中数 h 与"本批命中数 < K"的查询数。"""
    x, y = REF._as_case_arrays(case)
    n, m, k = x.shape[0], y.shape[0], int(case.k)
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx = (px.size - 1) if px.size > 1 else 1
    r2 = np.float64(np.float32(case.r)) ** 2
    ign = bool(case.ignore_same)
    xs = x.astype(np.float64)
    ys = y.astype(np.float64)
    hmin, cshort = 10 ** 9, 0
    for i in range(m):
        d2 = ((xs - ys[i]) ** 2).sum(axis=1)
        hit = d2 <= r2
        if ign and i < n:
            hit[i] = False
        h = int(hit.sum())
        hmin = min(hmin, h)
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = max(0, min(bx - 1, b))
        c = int(hit[px[b]:px[b + 1]].sum()) if bx >= 1 else h
        if c < k:
            cshort += 1
    return hmin, cshort


def desc(case, tag):
    hmin, cshort = stats(case)
    x, y = REF._as_case_arrays(case)
    return '%-20s n=%-6d m=%-5d k=%-3d bx=%d by=%d %-3s r=%-5g h_min=%-5d 本批<K的查询=%-3d' % (
        tag, x.shape[0], y.shape[0], case.k,
        len(np.asarray(case.ptr_x)) - 1, len(np.asarray(case.ptr_y)) - 1,
        case.dtype, case.r, hmin, cshort)


# ---------------- A) 单批：v2603 必须与 v324 逐字节相同（稠密档） ----------------
log('')
log('== A 列：单批（bx=by=1），v2603(0,1) vs v324 旧参数组 ==')
A = [
    ('c1-like', dict(seed=11, n=1024, m=75, d=2, k=32, r=0.30), (0, 0)),
    ('c3-like', dict(seed=13, n=2049, m=40, d=3, k=64, r=0.45), (1, 0)),
    ('c4-like', dict(seed=14, n=16385, m=33, d=2, k=64, r=0.18), (1, 0)),
    ('c5-like', dict(seed=15, n=57344, m=40, d=3, k=64, r=0.12), (1, 0)),
    ('c6-like', dict(seed=16, n=4097, m=40, d=2, k=8, r=0.08), (1, 0)),
    ('c7-like', dict(seed=17, n=1025, m=75, d=3, k=32, r=0.35, dtype='f16'), (0, 0)),
    ('dense-f16-k8', dict(seed=18, n=2049, m=33, d=2, k=8, r=0.5, dtype='f16'), (1, 0)),
    ('ign-same', dict(seed=19, n=1025, m=1025, d=2, k=16, r=0.10,
                      ignore_same=True, same_points=True), (1, 0)),
    ('r=0', dict(seed=20, n=4097, m=40, d=2, k=8, r=0.0), (1, 0)),
]
bad = 0
for tag, kw, old in A:
    case = REF.gen_case(**kw)
    u = run(E2603, case, 0, 1, tag='a_new')
    v = run(E324, case, old[0], old[1], tag='a_old')
    for bn in (40,):
        v2 = run(E324, case, old[0], old[1], bn=bn, tag='a_old40')
        u2 = run(E2603, case, 0, 1, bn=bn, tag='a_new40')
    ok = u is not None and v is not None and same(u, v)
    if not ok:
        bad += 1
    log('  %s  相同=%-5s  (bn=40 也相同=%s)' % (desc(case, tag), ok,
                                                u2 is not None and v2 is not None and same(u2, v2)))
log('  A 列结论: %s (%d 处不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))

# ---------------- B) 多批稠密：v2603 必须与 v324 的三区（用例 2 的现路径）相同 ----------------
log('')
log('== B 列：多批稠密（用例 2 形态），v2603(0,1) vs v324 三区(1,0) ==')
B = [
    ('c2-dense-bx4', dict(seed=31, n=1024, m=64, d=2, bx=4, k=8, r=0.60)),
    ('c2-dense-bx8-k32', dict(seed=32, n=2048, m=64, d=2, bx=8, k=32, r=0.80)),
    ('c2-dense-k63', dict(seed=33, n=1024, m=64, d=2, bx=4, k=63, r=0.90)),
]
bbad = 0
for tag, kw in B:
    case = REF.gen_case(**kw)
    u = run(E2603, case, 0, 1, tag='b_new')
    v = run(E324, case, 1, 0, tag='b_old')
    g1 = model(case, 1)
    ok = u is not None and v is not None and same(u, v)
    ok1 = u is not None and same(u, g1)
    if not ok:
        bbad += 1
    log('  %s  v2603==v324三区:%-5s  v2603==模型(全局×1):%-5s' % (desc(case, tag), ok, ok1))
log('  B 列结论: %s (%d 处不一致)' % ('PASS' if bbad == 0 else 'FAIL', bbad))

# ---------------- C) 稀疏：v2603 == 全局扫两遍模型；单批稀疏应与 v324 不同 ----------------
log('')
log('== C 列：稀疏，v2603(0,1) vs 模型(全局扫两遍) ／ vs v324 ==')
C = [
    ('single-sparse-k8', dict(seed=41, n=4097, m=40, d=2, k=8, r=0.05)),
    ('single-sparse-k64', dict(seed=42, n=8192, m=33, d=2, k=64, r=0.03)),
    ('mb-sparse-k8', dict(seed=43, n=1024, m=64, d=2, bx=4, k=8, r=0.08)),
    ('c8-like-bx1by4', dict(seed=44, n=1024, m=64, d=2, bx=1, by=4, k=8, r=0.08)),
    ('mb-sparse-k63', dict(seed=45, n=2048, m=96, d=2, bx=8, k=63, r=0.05)),
    ('h<k/2', dict(seed=46, n=4097, m=40, d=2, k=64, r=0.012)),
]
cbad = 0
for tag, kw in C:
    case = REF.gen_case(**kw)
    u = run(E2603, case, 0, 1, tag='c_new')
    g2 = model(case, 2)
    v = run(E324, case, 0, 0, tag='c_old')
    ok = u is not None and same(u, g2)
    if not ok:
        cbad += 1
    log('  %s  ==模型(×2):%-5s  v324基线不同:%s' % (desc(case, tag), ok,
                                                   (v is not None and not same(u, v))))
log('  C 列结论: %s (%d 处不一致)' % ('PASS' if cbad == 0 else 'FAIL', cbad))

io.open(os.path.join(HERE, '_p2_sem2603.log'), 'w', encoding='utf-8', newline='\n').write(
    '\n'.join(LOG) + '\n')
print('A_BAD=%d B_BAD=%d C_BAD=%d' % (bad, bbad, cbad))
sys.exit(0 if (bad == 0 and bbad == 0 and cbad == 0) else 1)
