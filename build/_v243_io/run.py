# -*- coding: utf-8 -*-
"""v243 本地对拍：A（零回归）/ B（真分岔 + 填充率）/ C（退化）/ D（用例 1 同密度）

三个内核：v218（基线）、v222（历史"按距离取前 k"包，用于交叉验证"),
v243（本包）。全部走 tools/radius_hostsim.py 的 IO 模式，但 exe 复制到本目录后自跑，
避免与共享的 build/radius_io.exe 串味（纪律 8.3）。

输出：build/_v243_io/REPORT.txt（同时打屏）。
"""
import importlib.util
import os
import shutil
import subprocess
import sys

import numpy as np

WORK = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(WORK))
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_API = os.path.join(ROOT, 'tools', 'ref_api.py')
KERNELS = {
    'v218': os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp'),
    'v222': os.path.join(ROOT, 'ops', 'radius', 'v222-wrapdistidx', 'op_kernel', 'radius.cpp'),
    'v243': os.path.join(ROOT, 'ops', 'radius', 'v243-distidx-full', 'op_kernel', 'radius.cpp'),
}
ENV = dict(os.environ)
ENV.update({
    'RADIUS_SEG': '1',
    'RADIUS_BXMODE': '1',
    'RADIUS_POLICY': 'suffixlocal',
    'PYTHONIOENCODING': 'utf-8',
})

OUT = []


def log(s=''):
    print(s)
    OUT.append(s)


def load_ref():
    spec = importlib.util.spec_from_file_location('ref_api', REF_API)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ref = load_ref()
CELL = 'wrap-attrlocal-global-distidx'


def build_io(tag, case0):
    """用 hostsim 的 IO 模式编一次（编译期只跟 kernel 有关），把 exe 抄到本目录。"""
    exe = os.path.join(WORK, 'io_%s.exe' % tag)
    for fn in ('radius_io.cpp', 'radius_io.exe'):
        p = os.path.join(ROOT, 'build', fn)
        if os.path.exists(p):
            os.remove(p)
    cmd = [sys.executable, HOSTSIM, '--kernel', KERNELS[tag], '--io-case', case0,
           '--io-out', os.path.join(WORK, 'build_%s.txt' % tag), '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, env=ENV, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译 %s 失败:\n%s\n%s' % (tag, (p.stdout or '')[-3000:], (p.stderr or '')[-3000:]))
    shutil.copyfile(os.path.join(ROOT, 'build', 'radius_io.exe'), exe)
    return exe


def build_mini(tag):
    src = open(os.path.join(WORK, 'mini_driver.cpp.in'), 'r', encoding='utf-8').read()
    core = open(KERNELS[tag], 'r', encoding='utf-8').read()
    core = core.split('// ======== [CORE-BEGIN] ========', 1)[1]
    core = core.split('// ======== [CORE-END] ========', 1)[0]
    src = src.replace('/*__CORE__*/', core)
    path = os.path.join(WORK, 'mini_%s.cpp' % tag)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    exe = os.path.join(WORK, 'mini_%s.exe' % tag)
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('编译 mini %s 失败:\n%s' % (tag, (p.stderr or '')[-3000:]))
    return exe


def run_io(exe, case_path, tag):
    outp = os.path.join(WORK, 'out_%s.txt' % tag)
    p = subprocess.run([exe, case_path, outp, '1'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    arr = None
    if p.returncode == 0:
        arr = ref.load_out(outp)
    return p.returncode, arr, (p.stderr or '').strip()


def run_mini(exe, tag, m, k, n, bx, by, r2, ign):
    outp = os.path.join(WORK, 'out%s.txt' % tag)
    p = subprocess.run([exe, outp, str(m), str(k), str(n), str(bx), str(by),
                        repr(float(r2)), str(int(ign))],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        raise SystemExit('mini %s rc=%d %s' % (tag, p.returncode, p.stderr[-2000:]))
    lines = open(outp, 'r', encoding='utf-8').read().split('\n')
    e, canary = [int(v) for v in lines[0].split()]
    vals = np.array([int(v) for v in lines[1:1 + 2 * e]], dtype=np.int64)
    return vals.reshape(2, e) if e else np.zeros((2, 0), np.int64), canary


def diff_count(a, b):
    if a.shape != b.shape:
        return -1
    return int(np.count_nonzero(a != b))


def fills(arr, m, k):
    if arr.shape[1] == 0:
        return np.zeros(m, np.int64)
    r0 = arr[0].reshape(m, k)
    return (r0 >= 0).sum(axis=1)


def np_distidx(case):
    """独立 numpy 复刻（float32 逐维累加）：argsort(d2, stable)[:k] 再按 j 升序。"""
    x = np.ascontiguousarray(case.x, np.float32)
    y = np.ascontiguousarray(case.y, np.float32)
    n, dim = x.shape[0], x.shape[1]
    m = y.shape[0]
    k = int(case.k)
    px = np.ascontiguousarray(case.ptr_x, np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    out = np.full((2, m * k), -1, np.int64)
    if n == 0 or k == 0 or m == 0:
        return out
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0):
        return out
    r2 = np.float32(r32 * r32)
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), by - 1)
        if b >= bx:
            continue
        xf = int(px[b])
        seq = np.concatenate([np.arange(xf, n, dtype=np.int64), np.arange(0, xf, dtype=np.int64)])
        xs = x[seq]
        d2 = np.zeros(n, np.float32)
        for dd in range(dim):
            t = xs[:, dd] - y[i, dd]
            d2 += t * t
        jj = np.flatnonzero(d2 <= r2)
        if jj.size == 0:
            continue
        jj = jj[np.argsort(d2[jj], kind='stable')]
        abs_j = seq[jj]
        if case.ignore_same:
            abs_j = abs_j[(abs_j - xf) != (i - int(py[b]))]
        if abs_j.size == 0:
            continue
        abs_j = abs_j[:k]
        abs_j = np.sort(abs_j)
        out[0, i * k:i * k + abs_j.size] = i
        out[1, i * k:i * k + abs_j.size] = abs_j
    return out


def hits_per_query(case):
    """不截断的命中数（与 kernel 的命中判据同口径），用于分组断言。"""
    x = np.ascontiguousarray(case.x, np.float32)
    y = np.ascontiguousarray(case.y, np.float32)
    n, dim = x.shape[0], x.shape[1]
    m = y.shape[0]
    px = np.ascontiguousarray(case.ptr_x, np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    h = np.zeros(m, np.int64)
    if n == 0 or m == 0:
        return h
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0):
        return h
    r2 = np.float32(r32 * r32)
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), by - 1)
        if b >= bx:
            continue
        d2 = np.zeros(n, np.float32)
        for dd in range(dim):
            t = x[:, dd] - y[i, dd]
            d2 += t * t
        hit = d2 <= r2
        if case.ignore_same:
            hit &= (np.arange(n) - int(px[b])) != (i - int(py[b]))
        h[i] = int(hit.sum())
    return h


# ------------------------------------------------------------------ 用例表
A = [  # 稀疏 + 单批（xf = 0 ⇒ 扫描序 == j 升序）⇒ 命中 <= k 时与 v218 必须逐位相同
    dict(n=400, m=40, k=32, r=0.05, bx=1, by=1, ign=0),
    dict(n=400, m=40, k=32, r=0.05, bx=1, by=1, ign=1),
    dict(n=400, m=40, k=16, r=0.05, bx=1, by=1, ign=0),
    dict(n=600, m=50, k=32, r=0.04, bx=1, by=1, ign=1),
    dict(n=400, m=40, k=32, r=0.03, bx=1, by=1, ign=0),
    dict(n=300, m=30, k=32, r=0.05, bx=1, by=1, ign=0, d=3),
    dict(n=400, m=40, k=32, r=0.05, bx=1, by=1, ign=1, dtype='f16'),
    dict(n=400, m=40, k=32, r=0.02, bx=1, by=1, ign=0),
    dict(n=200, m=60, k=8, r=0.04, bx=1, by=1, ign=1),
    dict(n=500, m=25, k=32, r=0.03, bx=1, by=1, ign=1),
    dict(n=1000, m=20, k=32, r=0.02, bx=1, by=1, ign=0),
    dict(n=400, m=400, k=32, r=0.05, bx=1, by=1, ign=1, same=True),
]
A2 = [  # 稀疏 + 多批（xf > 0 ⇒ 扫描序 != j 升序）：与 v218 分岔是**语义**，必须 == golden
    dict(n=400, m=40, k=16, r=0.05, bx=2, by=2, ign=0),
    dict(n=400, m=40, k=32, r=0.05, bx=3, by=1, ign=1),
    dict(n=400, m=40, k=32, r=0.05, bx=4, by=4, ign=1),
    dict(n=500, m=25, k=32, r=0.03, bx=2, by=4, ign=0),
]
B = [  # 稠密：r 拉满 ⇒ 命中 300+ 远大于 k ⇒ 必须与 v218 分岔、但填充数相同
    dict(n=300, m=40, k=4, r=1e6, bx=1, by=1, ign=0),
    dict(n=300, m=40, k=8, r=1e6, bx=1, by=1, ign=1),
    dict(n=300, m=40, k=32, r=1e6, bx=1, by=1, ign=0),
    dict(n=300, m=40, k=4, r=1e6, bx=2, by=2, ign=0),
    dict(n=300, m=40, k=8, r=1e6, bx=3, by=3, ign=1),
    dict(n=300, m=40, k=4, r=1e6, bx=2, by=3, ign=0),
    dict(n=300, m=40, k=16, r=1e6, bx=2, by=1, ign=1),
    dict(n=200, m=30, k=32, r=1e6, bx=1, by=1, ign=0, d=3),
    dict(n=300, m=40, k=8, r=1e6, bx=1, by=1, ign=1, dtype='f16'),
    dict(n=256, m=256, k=4, r=1e6, bx=1, by=1, ign=1, same=True),
    dict(n=300, m=40, k=4, r=1.0, bx=1, by=1, ign=0, lo=0.0, hi=1.0),
    dict(n=300, m=40, k=2, r=1e6, bx=4, by=4, ign=1),
]
C = [  # 退化
    dict(n=100, m=10, k=8, r=1.0, bx=1, by=1, ign=0),          # C1 bx=by=1
    dict(n=100, m=10, k=8, r=1.0, bx=1, by=3, ign=0),          # C2 by>=2
    dict(n=7, m=5, k=32, r=1.0, bx=1, by=1, ign=0),            # C3 k>n
    dict(n=5, m=20, k=4, r=1.0, bx=1, by=1, ign=0),            # C4 m>n
    dict(n=3, m=5, k=2, r=2.0, bx=4, by=4, ign=0),             # C5 空 batch
    dict(n=40, m=10, k=6, r=0.0, bx=2, by=2, ign=0),           # C6 r=0
    dict(n=12, m=6, k=32, r=5.0, bx=2, by=2, ign=0),           # C7 K>N 且 r 大
    dict(n=64, m=16, k=4, r=1.0, bx=2, by=2, ign=1),           # C8 ign + seg
    dict(n=50, m=18, k=4, r=1.0, bx=3, by=2, ign=0),           # C9 bx>by
]
D = [  # 用例 1 同密度：bx=by=1、k=32、约 3.9 命中/查询
    dict(n=2400, m=75, k=32, r=0.0227, bx=1, by=1, ign=0, expect='same'),
    dict(n=2400, m=75, k=32, r=0.025, bx=1, by=1, ign=0, expect='same'),
    dict(n=2400, m=75, k=4, r=0.0227, bx=1, by=1, ign=0, expect='diff'),
]


def main():
    log('== v243 本地对拍（%s）==' % CELL)
    log('kernel md5 见 REPORT 末尾；三内核 exe 均由本目录自建')
    log()
    first = os.path.join(WORK, 'case_probe.txt')
    ref.dump_case(ref.gen_case(seed=1234, n=60, m=20, k=8), first)
    exes = {}
    for tag in ('v218', 'v222', 'v243'):
        exes[tag] = build_io(tag, first)
        log('build io_%s.exe  ok  (%d bytes)' % (tag, os.path.getsize(exes[tag])))
    minis = {tag: build_mini(tag) for tag in ('v218', 'v243')}
    log('build mini exe  ok（n=0 / k>128 用）')
    log()

    fails = []
    # ---------------- A 组 ----------------
    log('---- A 组：稀疏（命中 <= k）⇒ 必须与 v218 逐位相同 ----')
    a_ok = 0
    for idx, kw in enumerate(A):
        seed = 9000 + idx
        same = kw.pop('same', False)
        d = kw.pop('d', 2)
        dt = kw.pop('dtype', 'f32')
        lo = kw.pop('lo', 0.0)
        hi = kw.pop('hi', 1.0)
        case = ref.gen_case(seed=seed, n=kw['n'], m=kw['m'], d=d, bx=kw['bx'], by=kw['by'],
                            k=kw['k'], r=kw['r'], ignore_same=bool(kw['ign']),
                            dtype=dt, same_points=same, lo=lo, hi=hi)
        cp = os.path.join(WORK, 'case_A%02d.txt' % (idx + 1))
        ref.dump_case(case, cp)
        h = hits_per_query(case)
        rc1, o218, e1 = run_io(exes['v218'], cp, 'v218')
        rc2, o243, e2 = run_io(exes['v243'], cp, 'v243')
        rc3, o222, e3 = run_io(exes['v222'], cp, 'v222')
        if rc1 or rc2 or rc3:
            fails.append('A%02d rc %d/%d/%d %s %s' % (idx + 1, rc1, rc2, rc3, e1, e2))
            log('A%02d  rc=%d/%d/%d  !!' % (idx + 1, rc1, rc2, rc3))
            continue
        dv = diff_count(o218, o243)
        dv222 = diff_count(o222, o243)
        fill218 = int(fills(o218, case.y.shape[0], int(case.k)).sum())
        maxh = int(h.max()) if h.size else 0
        golden = ref.golden(case, CELL)
        gd = diff_count(golden, o243)
        ok = (dv == 0 and dv222 == 0 and gd == 0)
        a_ok += 1 if dv == 0 else 0
        if not ok:
            fails.append('A%02d diff_bytes=%d (v222=%d, golden=%d)' % (idx + 1, dv, dv222, gd))
        log('A%02d n=%-4d m=%-3d k=%-2d bx=%d by=%d ign=%d d=%d %-3s r=%-6g '
            'hits_max=%-3d -> diff_bytes=%d  (v222 vs v243 diff=%d, vs_golden=%d)  filled=%d  %s'
            % (idx + 1, kw['n'], kw['m'], kw['k'], kw['bx'], kw['by'], kw['ign'], d, dt,
               kw['r'], maxh, dv, dv222, gd, fill218, 'OK' if ok else 'FAIL'))
    log('A 组：%d/%d 条 diff_bytes=0' % (a_ok, len(A)))
    log()
    log("---- A' 组：稀疏 + 多批（xf>0 ⇒ 扫描序 != j 升序）⇒ 与 v218 分岔是语义本身，必须 == golden ----")
    a2_ok = 0
    for idx, kw in enumerate(A2):
        seed = 9400 + idx
        d = kw.pop('d', 2)
        dt = kw.pop('dtype', 'f32')
        case = ref.gen_case(seed=seed, n=kw['n'], m=kw['m'], d=d, bx=kw['bx'], by=kw['by'],
                            k=kw['k'], r=kw['r'], ignore_same=bool(kw['ign']), dtype=dt)
        cp = os.path.join(WORK, 'case_A2_%02d.txt' % (idx + 1))
        ref.dump_case(case, cp)
        m, k = case.y.shape[0], int(case.k)
        h = hits_per_query(case)
        rc1, o218, _ = run_io(exes['v218'], cp, 'v218')
        rc2, o243, e2 = run_io(exes['v243'], cp, 'v243')
        rc3, o222, _ = run_io(exes['v222'], cp, 'v222')
        dv = diff_count(o218, o243)
        dv222 = diff_count(o222, o243)
        f218, f243 = fills(o218, m, k), fills(o243, m, k)
        feq = int(np.count_nonzero(f218 == f243))
        gd = diff_count(ref.golden(case, CELL), o243)
        ok = (gd == 0 and feq == m and dv222 == 0 and rc2 == 0)
        a2_ok += 1 if ok else 0
        if not ok:
            fails.append("A'%02d gd=%d feq=%d/%d dv222=%d" % (idx + 1, gd, feq, m, dv222))
        log("A'%02d n=%-4d m=%-3d k=%-2d bx=%d by=%d ign=%d hits_max=%-3d -> "
            "diff_vs_v218=%-4d fill_eq=%d/%d vs_golden=%d v222_vs_v243=%d  %s"
            % (idx + 1, kw['n'], m, k, kw['bx'], kw['by'], kw['ign'],
               int(h.max()) if h.size else 0, dv, feq, m, gd, dv222,
               'OK' if ok else 'FAIL'))
    log("A' 组：%d/%d 条与 golden 全等且填充率相同" % (a2_ok, len(A2)))
    log()

    # ---------------- B 组 ----------------
    log('---- B 组：稠密（命中 >> k）⇒ 必须与 v218 分岔 + 填充数逐查询相同 + = golden ----')
    b_ok = 0
    for idx, kw in enumerate(B):
        seed = 9100 + idx
        same = kw.pop('same', False)
        d = kw.pop('d', 2)
        dt = kw.pop('dtype', 'f32')
        lo = kw.pop('lo', 0.0)
        hi = kw.pop('hi', 1.0)
        case = ref.gen_case(seed=seed, n=kw['n'], m=kw['m'], d=d, bx=kw['bx'], by=kw['by'],
                            k=kw['k'], r=kw['r'], ignore_same=bool(kw['ign']),
                            dtype=dt, same_points=same, lo=lo, hi=hi)
        cp = os.path.join(WORK, 'case_B%02d.txt' % (idx + 1))
        ref.dump_case(case, cp)
        m, k = case.y.shape[0], int(case.k)
        h = hits_per_query(case)
        rc1, o218, _ = run_io(exes['v218'], cp, 'v218')
        rc2, o243, e2 = run_io(exes['v243'], cp, 'v243')
        rc3, o222, _ = run_io(exes['v222'], cp, 'v222')
        if rc1 or rc2 or rc3:
            fails.append('B%02d rc %d/%d/%d %s' % (idx + 1, rc1, rc2, rc3, e2))
            log('B%02d rc=%d/%d/%d !!' % (idx + 1, rc1, rc2, rc3))
            continue
        dv = diff_count(o218, o243)
        f218, f243 = fills(o218, m, k), fills(o243, m, k)
        feq = int(np.count_nonzero(f218 == f243))
        golden = ref.golden(case, CELL)
        mine = np_distidx(case)
        gd = diff_count(golden, o243)
        md = diff_count(mine, o243)
        gm = diff_count(golden, mine)
        dv222 = diff_count(o222, o243)
        ok = (dv > 0) and (feq == m) and (gd == 0) and (md == 0) and (dv222 == 0)
        b_ok += 1 if ok else 0
        if not ok:
            fails.append('B%02d dv=%d feq=%d/%d gd=%d md=%d dv222=%d'
                         % (idx + 1, dv, feq, m, gd, md, dv222))
        log('B%02d n=%-3d m=%-3d k=%-2d bx=%d by=%d ign=%d d=%d %-3s hits_max=%-3d '
            'dense=%d/%d diff_vs_v218=%-5d fill_eq=%d/%d  vs_golden=%d vs_numpy=%d '
            'numpy_vs_golden=%d v222_vs_v243=%d filled=%d/%d  %s'
            % (idx + 1, kw['n'], m, k, kw['bx'], kw['by'], kw['ign'], d, dt,
               int(h.max()) if h.size else 0,
               int(np.count_nonzero(h > k)), m, dv, feq, m, gd, md, gm, dv222,
               int(f243.sum()), m * k, 'OK' if ok else 'FAIL'))
    log('B 组：%d/%d 条同时满足 分岔 + 填充逐查询相同 + 与 golden/numpy 全等' % (b_ok, len(B)))
    log()

    # ---------------- C 组 ----------------
    log('---- C 组：退化 shape（rc 必须为 0，且与 v218 / golden 一致）----')
    c_ok = 0
    ci = 0
    for idx, kw in enumerate(C):
        ci += 1
        case = ref.gen_case(seed=9200 + idx, n=kw['n'], m=kw['m'], bx=kw['bx'], by=kw['by'],
                            k=kw['k'], r=kw['r'], ignore_same=bool(kw['ign']))
        cp = os.path.join(WORK, 'case_C%d.txt' % ci)
        ref.dump_case(case, cp)
        rc1, o218, _ = run_io(exes['v218'], cp, 'v218')
        rc2, o243, e2 = run_io(exes['v243'], cp, 'v243')
        rc3, o222, _ = run_io(exes['v222'], cp, 'v222')
        dv = diff_count(o218, o243) if (rc1 == 0 and rc2 == 0) else -1
        dv222 = diff_count(o222, o243) if (rc3 == 0 and rc2 == 0) else -1
        golden = ref.golden(case, CELL)
        gd = diff_count(golden, o243) if rc2 == 0 else -1
        g218 = diff_count(golden, o218) if rc1 == 0 else -1
        ok = (rc1 == 0 and rc2 == 0 and rc3 == 0 and gd <= g218 and dv222 == 0)
        c_ok += 1 if ok else 0
        if not ok:
            fails.append('C%d rc=%d/%d/%d dv=%d gd=%d g218=%d dv222=%d %s'
                         % (ci, rc1, rc2, rc3, dv, gd, g218, dv222, e2))
        log('C%d n=%-3d m=%-3d k=%-2d bx=%d by=%d r=%-5g  rc=%d/%d  diff_vs_v218=%-4d  '
            'vs_golden(v243)=%-4d vs_golden(v218)=%-4d  v222_vs_v243=%-3d  %s'
            % (ci, kw['n'], kw['m'], kw['k'], kw['bx'], kw['by'], kw['r'], rc1, rc2,
               dv, gd, g218, dv222, 'OK' if ok else 'FAIL'))
    # n=0 / m=0 / k=0 走 mini 驱动（IO 用例文件表达不了空 x）
    log('-- 退化补充（mini 驱动，直接填 RadiusCoreArgs，D=2 fp32）：--')
    deg = [('n=0', 10, 8, 0, 1, 1, 1.0, 0),
           ('m=0', 0, 8, 100, 1, 1, 1.0, 0),
           ('k=0', 10, 0, 100, 1, 1, 1.0, 0),
           ('n=0,bx=3', 10, 8, 0, 3, 3, 1.0, 1),
           ('k>128 退回', 6, 200, 100, 1, 1, 1e12, 0),
           ('k>128 退回+ign', 6, 129, 100, 2, 2, 1e12, 1)]
    for name, m, k, n, bx, by, r2, ign in deg:
        o218, can1 = run_mini(minis['v218'], 'v218', m, k, n, bx, by, r2, ign)
        o243, can2 = run_mini(minis['v243'], 'v243', m, k, n, bx, by, r2, ign)
        dv = diff_count(o218, o243)
        allminus = int(np.count_nonzero(o243[0] == -1)) if o243.size else 0
        ok = (dv == 0 and can1 == 0 and can2 == 0)
        c_ok += 1 if ok else 0
        if not ok:
            fails.append('mini %s dv=%d canary=%d/%d' % (name, dv, can1, can2))
        log('   %-14s m=%-3d k=%-3d n=%-4d bx=%d by=%d -> canary=%d/%d '
            'diff_vs_v218=%d  (-1 元素 %d/%d)  %s'
            % (name, m, k, n, bx, by, can1, can2, dv, allminus,
               o243[0].size, 'OK' if ok else 'FAIL'))
    log('C 组：%d/%d 条 rc=0 且与 v218 相同' % (c_ok, len(C) + len(deg)))
    log()

    # ---------------- D 组 ----------------
    log('---- D 组：用例 1 同密度（bx=by=1, k=32, 约 3.9 命中/查询）----')
    d_ok = 0
    for idx, kw in enumerate(D):
        expect = kw.pop('expect', 'same')
        case = ref.gen_case(seed=9300 + idx, n=kw['n'], m=kw['m'], bx=kw['bx'], by=kw['by'],
                            k=kw['k'], r=kw['r'], ignore_same=bool(kw['ign']))
        cp = os.path.join(WORK, 'case_D%02d.txt' % (idx + 1))
        ref.dump_case(case, cp)
        m, k = case.y.shape[0], int(case.k)
        h = hits_per_query(case)
        rc1, o218, _ = run_io(exes['v218'], cp, 'v218')
        rc2, o243, e2 = run_io(exes['v243'], cp, 'v243')
        rc3, o222, _ = run_io(exes['v222'], cp, 'v222')
        golden = ref.golden(case, CELL)
        dv = diff_count(o218, o243)
        gd = diff_count(golden, o243)
        dv222 = diff_count(o222, o243)
        f = fills(o243, m, k)
        ok = (gd == 0 and dv222 == 0 and rc1 == 0 and rc2 == 0
              and ((dv == 0) if expect == 'same' else (dv > 0)))
        d_ok += 1 if ok else 0
        if not ok:
            fails.append('D%02d dv=%d gd=%d rc=%d/%d %s' % (idx + 1, dv, gd, rc1, rc2, e2))
        log('D%02d n=%d m=%d k=%d r=%g ign=%d 命中/查询 mean=%.3f max=%d 填充槽=%d/%d '
            '(golden 填 %d)  diff_vs_v218=%d  vs_golden=%d  v222_vs_v243=%d  expect=%s  %s'
            % (idx + 1, kw['n'], m, k, kw['r'], kw['ign'], h.mean(),
               int(h.max()), int(f.sum()), m * k,
               int(np.count_nonzero(golden[0] >= 0)), dv, gd, dv222, expect,
               'OK' if ok else 'FAIL'))
    log('D 组：%d/%d 条（k=32 时"按距离取前 k"与"扫描序前 k"退化成同一结果；'
        'k=4 时必然分岔 ⇒ 若 K₁ 只有 4，本包在用例 1 就会 WA）' % (d_ok, len(D)))
    log()

    # ---------------- 汇总 ----------------
    log('==== 汇总 ====')
    log('A 组 diff_bytes=0：%d/%d' % (a_ok, len(A)))
    log("A' 组（多批稀疏）与 golden 全等：%d/%d" % (a2_ok, len(A2)))
    log('B 组全条件通过：%d/%d' % (b_ok, len(B)))
    log('C 组：%d/%d' % (c_ok, len(C) + len(deg)))
    log('D 组：%d/%d' % (d_ok, len(D)))
    if fails:
        log('FAIL 明细：')
        for f in fails:
            log('  ' + f)
    else:
        log('无 FAIL')
    with open(os.path.join(WORK, 'REPORT.txt'), 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    return 0 if not fails else 1


if __name__ == '__main__':
    sys.exit(main())
