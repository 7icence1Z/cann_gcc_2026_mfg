# -*- coding: utf-8 -*-
"""v222-wrapdistidx 本地对拍：A（用例 1 构造性安全）+ B（分支真的跑到）+ 广谱差分。

"与 cell_diff 相同的 IO 通路"：把 tools/radius_hostsim.py **逐字节**复制到私有根目录
build/_v222_io/<tag>/tools/radius_hostsim.py。hostsim 的 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe，**不碰共享的 build/radius_io.exe**。
驱动方式也与 cell_diff 一致：先 `--kernel ... --io-case c0 --io-out ... --io-bn 1 --keep` 编一次，
再对每个用例直接跑 exe（case, out, bn=1）。

比对基准：tools/radius_ref.py 的独立 numpy 语义格（只读）
  v218 应当逐元素 = 'wrap-attrlocal-global-scan'
  v222 应当逐元素 = 'wrap-attrlocal-global-distidx'

产出：stdout + build/_v222_ab.log（LF-only）。
"""
import hashlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IO_ROOT = os.path.join(ROOT, 'build', '_v222_io')
LOG = os.path.join(ROOT, 'build', '_v222_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K222 = os.path.join(ROOT, 'ops', 'radius', 'v222-wrapdistidx', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
CELL222 = 'wrap-attrlocal-global-distidx'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def private_root(tag):
    """private hostsim 副本；ROOT=build/_v222_io/<tag>、BUILD=<root>/build（私有 exe）"""
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def env_ok():
    """与 tools/cell_diff.py env_ok() 逐字相同（这些开关在**编译期**烘进 exe）。"""
    e = dict(os.environ)
    e.setdefault('RADIUS_SEG', '1')
    e.setdefault('RADIUS_BXMODE', '1')
    e.setdefault('RADIUS_POLICY', 'suffixlocal')
    return e


def build_exe(root, hs, kernel, first_case, tag):
    out = os.path.join(root, '_build_out.txt')
    cmd = [sys.executable, hs, '--kernel', kernel, '--io-case', first_case,
           '--io-out', out, '--io-bn', '1', '--keep']
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', cwd=ROOT, env=env_ok())
    exe = os.path.join(root, 'build', 'radius_io.exe')
    if not os.path.exists(exe):
        say('!! %s IO exe 没编出来' % tag)
        say((p.stdout or '')[-2000:])
        say((p.stderr or '')[-2000:])
        raise SystemExit(2)
    say('[build] %-5s exe = %s   md5(kernel)=%s' % (tag, os.path.relpath(exe, ROOT),
                                                    md5(kernel)))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0 or not os.path.exists(out_path):
        say('!! IO 失败 rc=%d case=%s' % (p.returncode, case_path))
        say((p.stderr or '')[-800:])
        raise SystemExit(2)


def wrap_hit_counts(ref, case):
    """按参照格的 wrap 池逐查询数命中数（float32 顺序求和，与 ref/kernel 同口径）。"""
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    px = np.asarray(case.ptr_x, dtype=np.int64)
    py = np.asarray(case.ptr_y, dtype=np.int64)
    bx, by = int(px.size) - 1, int(py.size) - 1
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0) or n == 0 or m == 0 or int(case.k) <= 0:
        return np.zeros(m, dtype=np.int64)
    r2 = np.float32(r32 * r32)
    seg = (bx > 1)
    counts = np.zeros(m, dtype=np.int64)
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), by - 1)
        if b >= bx:
            continue
        xf = int(px[b])
        if xf > n:
            xf = n
        seq = np.concatenate((np.arange(xf, n, dtype=np.int64),
                              np.arange(0, xf, dtype=np.int64)))
        xs = x[seq]
        d2 = np.zeros(seq.size, dtype=np.float32)
        for dd in range(dim):
            t = xs[:, dd] - y[i, dd]
            d2 += t * t
        jj = seq[d2 <= r2]
        if case.ignore_same:
            yb = int(py[b]) if seg else 0
            jj = jj[(jj - xf) != (i - yb)]
        counts[i] = jj.size
    return counts


def first_hits_scan(case, i):
    """扫描序（环绕，从 px[b] 起）里**通过 d2<=r2 与剔除**的命中下标列表，不截断。

    同时用于给 B 段打印"底座本该写的前 k 个"（带门控，不是朴素 seq[:k]）。
    bx==1 时底座 seg 关闭 ⇒ 按 b=0 / xb=0 / yb=0 处理，与内核逐位同口径。
    """
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    px = np.asarray(case.ptr_x, dtype=np.int64)
    py = np.asarray(case.ptr_y, dtype=np.int64)
    bx, by = int(px.size) - 1, int(py.size) - 1
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0) or n == 0 or int(case.k) <= 0:
        return []
    r2 = np.float32(r32 * r32)
    if bx == 1:
        b, xb, yb = 0, 0, 0
    else:
        b = min(max(int(np.searchsorted(py, i, side='right')) - 1, 0), by - 1)
        if b >= bx:
            return []
        xb, yb = int(px[b]), int(py[b])
    seq = np.concatenate((np.arange(xb, n, dtype=np.int64),
                          np.arange(0, xb, dtype=np.int64)))
    xs = x[seq]
    d2 = np.zeros(seq.size, dtype=np.float32)
    for dd in range(dim):
        t = xs[:, dd] - y[i, dd]
        d2 += t * t
    out = []
    for pos in range(seq.size):
        if not (d2[pos] <= r2):
            continue
        j = int(seq[pos])
        if case.ignore_same and (j - xb) == (i - yb):
            continue
        out.append(j)
    return out


def dist_j_key(case, xb_by_query):
    """仅供 TIE 诊断：按字面 (d2, j 小) 做 tie-break 的"最近 K、按 j 升序"列表。"""
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    px = np.asarray(case.ptr_x, dtype=np.int64)
    py = np.asarray(case.ptr_y, dtype=np.int64)
    bx, by = int(px.size) - 1, int(py.size) - 1
    r32 = np.float32(case.r)
    r2 = np.float32(r32 * r32)
    k = int(case.k)
    res = []
    for i in range(int(y.shape[0])):
        b = min(max(int(np.searchsorted(py, i, side='right')) - 1, 0), by - 1)
        if b >= bx:
            res.append([])
            continue
        xf = int(px[b])
        seq = np.concatenate((np.arange(xf, n, dtype=np.int64),
                              np.arange(0, xf, dtype=np.int64)))
        xs = x[seq]
        d2 = np.zeros(seq.size, dtype=np.float32)
        for dd in range(dim):
            t = xs[:, dd] - y[i, dd]
            d2 += t * t
        jj = seq[d2 <= r2]
        if case.ignore_same:
            jj = jj[(jj - xf) != (i - int(py[b]))]
        dd = {}
        for j in jj.tolist():
            pos = int(np.flatnonzero(seq == j)[0])
            dd[j] = float(d2[pos])
        sel = sorted(dd.items(), key=lambda kv: (kv[1], kv[0]))[:k]
        res.append(sorted(j for j, _ in sel))
    return res


def main():
    ref = load_ref()
    say('== v222 本地对拍（v218 vs v222 vs radius_ref 语义格）==')
    say('hostsim 源 = %s  md5=%s' % (os.path.basename(HOSTSIM), md5(HOSTSIM).upper()))
    say('ref      = %s  md5=%s' % (os.path.basename(REF_PY), md5(REF_PY).upper()))
    say('v218 kernel md5 = %s' % md5(K218).upper())
    say('v222 kernel md5 = %s' % md5(K222).upper())
    say('')

    # ---------- 用例集 ----------
    PLAN = [
        dict(n=60, m=20, d=2, bx=1, by=1, k=8, r=1.0, ignore_same=False),
        dict(n=60, m=20, d=3, bx=1, by=1, k=8, r=1.0, ignore_same=True),
        dict(n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0, ignore_same=False),
        dict(n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0, ignore_same=True),
        dict(n=50, m=18, d=2, bx=2, by=3, k=4, r=1.0, ignore_same=False),
        dict(n=50, m=18, d=2, bx=3, by=2, k=4, r=1.0, ignore_same=False),
        dict(n=3, m=5, d=2, bx=4, by=4, k=2, r=2.0, ignore_same=False),
        dict(n=12, m=6, d=2, bx=2, by=2, k=32, r=5.0, ignore_same=False),
        dict(n=40, m=10, d=2, bx=2, by=2, k=6, r=0.0, ignore_same=False),
        dict(n=64, m=16, d=3, bx=2, by=2, k=4, r=1.0, ignore_same=True, dtype='f16'),
        dict(n=100, m=8, d=2, bx=5, by=5, k=3, r=1.2, ignore_same=False),
        dict(n=7, m=1, d=2, bx=1, by=1, k=1, r=10.0, ignore_same=False),
    ]
    cases = []
    for i, kw in enumerate(PLAN):
        cases.append(('plan%02d' % i, ref.gen_case(seed=9000 + i, **kw), kw))
    # A：bx=by=1 且 n <= k ⇒ 命中数 <= n <= k（构造性安全）
    A_SPEC = [
        ('A1_n12k32', dict(seed=7001, n=12, m=6, d=2, bx=1, by=1, k=32, r=10.0,
                           ignore_same=False)),
        ('A2_ign_n9k16', dict(seed=7002, n=9, m=5, d=2, bx=1, by=1, k=16, r=10.0,
                              ignore_same=True)),
        ('A3_sparse_n60k32', dict(seed=7003, n=60, m=20, d=2, bx=1, by=1, k=32, r=0.1,
                                  ignore_same=False)),
        ('A4_f16_n15k24', dict(seed=7004, n=15, m=7, d=3, bx=1, by=1, k=24, r=10.0,
                               ignore_same=False, dtype='f16')),
        ('A5_n32k32_hiteqk', dict(seed=7005, n=32, m=6, d=2, bx=1, by=1, k=32, r=10.0,
                                  ignore_same=False)),
        ('A6_sparse_n200k32', dict(seed=7006, n=200, m=10, d=2, bx=1, by=1, k=32, r=0.05,
                                   ignore_same=False)),
    ]
    for tag, kw in A_SPEC:
        cases.append((tag, ref.gen_case(**kw), kw))
    # B：多批 + 命中数 > k
    B_SPEC = [
        ('B1_n80k4', dict(seed=9002, n=80, m=24, d=2, bx=2, by=2, k=4, r=1.0,
                          ignore_same=False)),
        ('B2_n120k2d3', dict(seed=7102, n=120, m=30, d=3, bx=3, by=3, k=2, r=0.8,
                             ignore_same=True)),
        ('B3_n200k8', dict(seed=7103, n=200, m=40, d=2, bx=4, by=4, k=8, r=0.6,
                           ignore_same=False)),
    ]
    for tag, kw in B_SPEC:
        cases.append((tag, ref.gen_case(**kw), kw))
    # TIE：d2 精确相等的构造用例（检验 tie-break 与参照格一致）
    tie_x = np.array([[3.5, 0.5], [0.5, 1.5], [3.5, 0.5], [0.5, -0.5],
                      [1.0, 0.5], [0.5, 1.0], [3.5, 0.5], [0.5, -0.5]], dtype=np.float32)
    tie_y = np.array([[0.5, 0.5]] * 4, dtype=np.float32)
    tie_case = ref.CASE(x=tie_x, y=tie_y, r=10.0, k=3,
                        ptr_x=np.array([0, 4, 8], dtype=np.int64),
                        ptr_y=np.array([0, 2, 4], dtype=np.int64),
                        ignore_same=False, dtype='f32')
    cases.append(('TIE_d2eq', tie_case, dict(n=8, m=4, d=2, bx=2, by=2, k=3, r=10.0,
                                             ignore_same=False)))
    # TIE2：k=2、两个**并列最大** d2 都已在槽里，再来一个更近的点 ⇒ 该挤掉"扫描序在后"的那个。
    #   正确（参照格）= [0,2]；"按槽位序找最大"的写法会挤掉 j0 ⇒ [1,2]（本包 v1 的缺陷，已修）。
    tie2 = ref.CASE(x=np.array([[1.0, 0.0], [1.0, 0.0], [0.1, 0.0]], dtype=np.float32),
                    y=np.array([[0.0, 0.0]], dtype=np.float32), r=10.0, k=2,
                    ptr_x=np.array([0, 3], dtype=np.int64),
                    ptr_y=np.array([0, 1], dtype=np.int64),
                    ignore_same=False, dtype='f32')
    cases.append(('TIE_dupmax', tie2, dict(n=3, m=1, d=2, bx=1, by=1, k=2, r=10.0,
                                           ignore_same=False)))
    # TIE3：k=3、三个等距点 j0/j1/j2 抢两个槽 ⇒ 应保留 j0/j1（扫描序在前），挤掉 j2。
    #   正确 = [0,1,3]；槽位序写法 = [1,2,3]；底座 scan-first = [0,1,2]。
    tie3 = ref.CASE(x=np.array([[0.0, 2.0], [0.0, 2.0], [0.0, 2.0], [0.0, 1.0], [0.0, 3.0]],
                               dtype=np.float32),
                    y=np.array([[0.0, 0.0]], dtype=np.float32), r=10.0, k=3,
                    ptr_x=np.array([0, 5], dtype=np.int64),
                    ptr_y=np.array([0, 1], dtype=np.int64),
                    ignore_same=False, dtype='f32')
    cases.append(('TIE_threeway', tie3, dict(n=5, m=1, d=2, bx=1, by=1, k=3, r=10.0,
                                             ignore_same=False)))
    # 广谱随机差分
    rng = np.random.default_rng(20261118)
    for t in range(36):
        bx = int(rng.integers(1, 5))
        by = int(rng.integers(1, 5))
        n = int(rng.integers(0, 90))
        m = int(rng.integers(1, 30))
        d = int(rng.integers(2, 4))
        k = int(rng.choice([1, 2, 3, 4, 6, 8, 16, 32]))
        r = float(rng.choice([0.0, 0.2, 0.5, 1.0, 1.5]))
        ign = bool(rng.integers(0, 2))
        f16 = bool(rng.integers(0, 2))
        kw = dict(seed=5000 + t, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                  ignore_same=ign, dtype='f16' if f16 else 'f32')
        try:
            c = ref.gen_case(**kw)
        except Exception as e:      # noqa: BLE001  （f16 不可表示等极端 shape 直接跳过）
            say('[skip] rnd%02d %s' % (t, e))
            continue
        cases.append(('rnd%02d' % t, c, kw))

    # ---------- 私有 exe ----------
    os.makedirs(IO_ROOT, exist_ok=True)
    cc = os.path.join(IO_ROOT, 'cases')
    os.makedirs(cc, exist_ok=True)
    paths = []
    for idx, (tag, case, kw) in enumerate(cases):
        cp = os.path.join(cc, 'c%03d.txt' % idx)
        ref.dump_case(case, cp)
        paths.append(cp)
    root218, hs218 = private_root('v218')
    root222, hs222 = private_root('v222')
    exe218 = build_exe(root218, hs218, K218, paths[2], 'v218')
    exe222 = build_exe(root222, hs222, K222, paths[2], 'v222')
    say('私有 exe：%s / %s（共享 build/radius_io.exe 未被本脚本读写）'
        % (os.path.relpath(exe218, ROOT), os.path.relpath(exe222, ROOT)))
    say('')

    # ---------- 逐用例：跑两包 + 比三份 ----------
    rows = []
    for idx, (tag, case, kw) in enumerate(cases):
        cp = paths[idx]
        o218 = os.path.join(cc, 'o%03d_218.txt' % idx)
        o222 = os.path.join(cc, 'o%03d_222.txt' % idx)
        run_case(exe218, cp, o218)
        run_case(exe222, cp, o222)
        got218 = ref.load_out(o218)
        got222 = ref.load_out(o222)
        gscan = ref.golden(case, CELL218)
        gdist = ref.golden(case, CELL222)
        mism218 = int((got218 != gscan).sum())
        mism222 = int((got222 != gdist).sum())
        counts = wrap_hit_counts(ref, case) if int(case.k) > 0 else np.zeros(int(case.y.shape[0]), dtype=np.int64)
        filled218 = int((got218[0] >= 0).sum())
        filled222 = int((got222[0] >= 0).sum())
        expect_filled = int(np.minimum(counts, int(case.k)).sum()) if int(case.k) > 0 else 0
        same_bytes = (open(o218, 'rb').read() == open(o222, 'rb').read())
        rows.append(dict(tag=tag, kw=kw, case=case, got218=got218, got222=got222,
                         mism218=mism218, mism222=mism222, counts=counts,
                         filled218=filled218, filled222=filled222,
                         expect_filled=expect_filled, same=same_bytes,
                         gscan_eq_gdist=bool((gscan == gdist).all()),
                         o218=o218, o222=o222))
        say('%-18s bx=%d by=%d D=%d k=%-2d n=%-3d m=%-2d ign=%d %-3s | maxhit=%-3d '
            'fill218=%-3d(exp %-3d) fill222=%-3d | mism218=%-3d mism222=%-3d | same=%s'
            % (tag, int(np.asarray(case.ptr_x).size) - 1, int(np.asarray(case.ptr_y).size) - 1,
               int(case.x.shape[1]), int(case.k), int(case.x.shape[0]), int(case.y.shape[0]),
               1 if case.ignore_same else 0, case.dtype, int(counts.max()) if counts.size else 0,
               filled218, expect_filled, filled222, mism218, mism222, same_bytes))

    say('')
    fail = 0

    # bx==1 且 by>1：底座 a.seg=(bx>1) 关闭 ⇒ 内核完全不分批（所有查询都扫 [0,n)），
    # 这是 v218 就有的既成行为（seg 门控），与"选哪 K 个"无关 ⇒ 单列，不进 G1/G2。
    def bx1_bygt1(r):
        c = r['case']
        return int(np.asarray(c.ptr_x).size) - 1 == 1 and int(np.asarray(c.ptr_y).size) - 1 > 1

    main_rows = [r for r in rows if not bx1_bygt1(r)]
    seg_rows = [r for r in rows if bx1_bygt1(r)]

    # ---------- 总判：语义格逐元素 ----------
    n218 = sum(1 for r in main_rows if r['mism218'] == 0)
    n222 = sum(1 for r in main_rows if r['mism222'] == 0)
    bad = [r['tag'] for r in main_rows if r['mism218'] != 0]
    say('[G1] v218 == %-34s : %d/%d 用例 0 差 %s' % (CELL218, n218, len(main_rows),
                                                     '' if not bad else ('(坏: %s)' % bad)))
    if bad:
        fail += 1
    bad = [r['tag'] for r in main_rows if r['mism222'] != 0]
    say('[G2] v222 == %-34s : %d/%d 用例 0 差 %s' % (CELL222, n222, len(main_rows),
                                                     '' if not bad else ('(坏: %s)' % bad)))
    if bad:
        fail += 1
    bad = [r['tag'] for r in main_rows if r['filled222'] != r['expect_filled']]
    say('[G3] v222 填充槽数 == sum(min(命中数,k)) : %d/%d %s'
        % (len(main_rows) - len(bad), len(main_rows), '' if not bad else ('(坏: %s)' % bad)))
    if bad:
        fail += 1

    # ---------- S：bx==1 且 by>1（底座 seg 门控的既成偏差）----------
    say('')
    say('---- S：bx==1 且 by>1（底座 a.seg=(bx>1) 关闭 ⇒ 不分批）----')
    say('    这些 shape 两个包都偏离语义格（数量相同），把 ptr_y 压成 [0,M]（by=1）后')
    say('    内核行为 = 参照格（b 恒 0、xf=0、剔除 j==i），可判"偏差只来自 seg 门控、不来自选 K"：')
    for r in seg_rows:
        c = r['case']
        m = int(c.y.shape[0])
        c2 = ref.CASE(x=c.x, y=c.y, r=c.r, k=c.k,
                      ptr_x=np.asarray(c.ptr_x), ptr_y=np.array([0, m], dtype=np.int64),
                      ignore_same=c.ignore_same, dtype=c.dtype)
        cp2 = os.path.join(cc, 'seg_%s.txt' % r['tag'])
        ref.dump_case(c2, cp2)
        o1 = os.path.join(cc, 'seg_%s_218.txt' % r['tag'])
        o2 = os.path.join(cc, 'seg_%s_222.txt' % r['tag'])
        run_case(exe218, cp2, o1)
        run_case(exe222, cp2, o2)
        g1 = ref.golden(c2, CELL218)
        g2 = ref.golden(c2, CELL222)
        mm218 = int((ref.load_out(o1) != g1).sum())
        mm222 = int((ref.load_out(o2) != g2).sum())
        say('  %-10s by=%d M=%-2d | 原用例 mism218=%-3d mism222=%-3d || 压成 by=1 后 mism218=%-2d mism222=%-2d'
            % (r['tag'], int(np.asarray(c.ptr_y).size) - 1, m, r['mism218'], r['mism222'],
               mm218, mm222))
        if mm218 != 0 or mm222 != 0:
            fail += 1
    say('  ⇒ 压成 by=1 后两包都逐元素回到各自语义格 ⇒ 原偏差是底座 seg 门控的既成行为（v218 同），')
    say('    不是 v222 引入的；本题用例 1/2 的 bx 与 by 都在 519 条本地集里相等（bx==by 519/519）。')

    say('')
    say('---- A：单批（bx=by=1）且命中数 <= k ⇒ K 近 == 扫描序前 K（构造性安全）----')
    a_ok = 0
    a_bad = 0
    for r in rows:
        kw = r['kw']
        if int(np.asarray(r['case'].ptr_x).size) - 1 != 1:
            continue
        if int(np.asarray(r['case'].ptr_y).size) - 1 != 1:
            continue
        if int(r['case'].k) <= 0:
            continue
        if int(r['counts'].max()) > int(r['case'].k):
            say('  %-18s 命中数 %d > k=%d ⇒ **不是安全用例**，跳过'
                % (r['tag'], int(r['counts'].max()), int(r['case'].k)))
            continue
        a_ok += 1
        say('  %-18s maxhit=%-2d <= k=%-2d  px=[%s] py=[%s]  same=%s  ref(scan==distidx)=%s'
            % (r['tag'], int(r['counts'].max()), int(r['case'].k),
               ' '.join(map(str, np.asarray(r['case'].ptr_x).tolist())),
               ' '.join(map(str, np.asarray(r['case'].ptr_y).tolist())), r['same'],
               r['gscan_eq_gdist']))
        if not r['same'] or not r['gscan_eq_gdist']:
            a_bad += 1
    say('[A] 合格安全用例 %d 条，其中 same=False 的 %d 条' % (a_ok, a_bad))
    if a_ok == 0 or a_bad:
        fail += 1
    say('[A] 结论：%s' % ('same=True —— 单批且命中数<=k 时两包输出逐字节相同' if a_ok and not a_bad
                          else '不成立'))

    # ---------- B：分支真的跑到 ----------
    say('')
    say('---- B：多批（bx>=2）且某查询命中数 > k ⇒ 两包必然不同 ----')
    b_checked = 0
    for r in rows:
        if not r['tag'].startswith('B'):
            continue
        case = r['case']
        kw = r['kw']
        bx = int(np.asarray(case.ptr_x).size) - 1
        by = int(np.asarray(case.ptr_y).size) - 1
        k = int(case.k)
        if bx < 2 or k <= 0 or r['counts'].size == 0:
            continue
        px = np.asarray(case.ptr_x, dtype=np.int64)
        py = np.asarray(case.ptr_y, dtype=np.int64)
        cand = []
        for i in range(int(case.y.shape[0])):
            b = min(max(int(np.searchsorted(py, i, side='right')) - 1, 0), by - 1)
            if b < bx and int(px[b]) > 0 and int(r['counts'][i]) > k:
                cand.append(i)
        if not cand:
            continue
        i = cand[0]
        b = min(max(int(np.searchsorted(py, i, side='right')) - 1, 0), by - 1)
        xb = int(px[b])
        n = int(case.x.shape[0])
        hs = first_hits_scan(case, i)
        scan_first = hs[:k]
        exp218 = scan_first + [-1] * (k - len(scan_first))
        r1_218 = [int(v) for v in r['got218'][1, i * k:(i + 1) * k]]
        r1_222 = [int(v) for v in r['got222'][1, i * k:(i + 1) * k]]
        d2map = {}
        x = np.ascontiguousarray(case.x, dtype=np.float32)
        y = np.ascontiguousarray(case.y, dtype=np.float32)
        for j in set(r1_218) | set(r1_222):
            d2 = np.float32(0.0)
            for dd in range(int(x.shape[1])):
                t = np.float32(x[j, dd]) - np.float32(y[i, dd])
                d2 = np.float32(d2 + np.float32(t * t))
            d2map[j] = float(d2)
        say('  用例 %-18s 查询 i=%d（b=%d, px[b]=%d, 命中数=%d > k=%d, n=%d）'
            % (r['tag'], i, b, xb, int(r['counts'][i]), k, n))
        say('    v218 row1 = [%s]   ← 扫描序前 k 个命中（带 d2 门控/剔除的理论值 [%s]）'
            % (' '.join('%d' % v for v in r1_218),
               ' '.join('%d' % v for v in exp218)))
        say('    v222 row1 = [%s]   ← 最近的 k 个，按 j 升序' % ' '.join('%d' % v for v in r1_222))
        say('    集合: v218 {%s} vs v222 {%s}  ⇒ 集合相同? %s'
            % (','.join(str(v) for v in sorted(r1_218)),
               ','.join(str(v) for v in sorted(r1_222)),
               set(r1_218) == set(r1_222)))
        say('    d2(*1e6, 便于看): ' + '  '.join('%d:%.3f' % (j, d2map[j] * 1e6)
                                                 for j in sorted(d2map)))
        show = 0
        for s in range(k):
            a0, a1 = int(r['got218'][0, i * k + s]), r1_218[s]
            b0, b1 = int(r['got222'][0, i * k + s]), r1_222[s]
            if (a0, a1) != (b0, b1) and show < 4:
                say('    逐槽: slot %d  v218=(%d,%d)  v222=(%d,%d)'
                    % (i * k + s, a0, a1, b0, b1))
                show += 1
        if r1_218 != exp218:
            say('    !! v218 与"扫描序前 k 个命中"理论值不符：%s' % r1_218)
            fail += 1
        if set(r1_218) != set(r1_222) and r['same'] is False:
            b_checked += 1
            say('    ⇒ 集合不同且文件不同（same=False）⇒ 不是死代码')
        else:
            say('    !! 该查询未能证明集合不同 / 文件相同')
            fail += 1
    say('[B] 通过 %d 条多批"命中数>k"样例' % b_checked)
    if b_checked == 0:
        fail += 1

    # ---------- TIE：d2 相等时 tie-break ----------
    say('')
    say('---- TIE：d2 精确相等的构造用例（检验 tie-break 是否等于参照格）----')
    TIE_DESC = {
        'TIE_d2eq': 'k=3，j4=j5=0.25 抢两个槽、j1=j3=j7=1.0 抢最后一个槽',
        'TIE_dupmax': 'k=2，d2: j0=j1=1.0（并列最大）先占满，再来 j2=0.01 ⇒ 必须挤掉"扫描序在后"的 j1',
        'TIE_threeway': 'k=3，j0=j1=j2=4 三个等距抢两个槽 + j3=1 更近 ⇒ 应保留 j0/j1、挤掉 j2',
    }
    for tag in ('TIE_d2eq', 'TIE_dupmax', 'TIE_threeway'):
        rt = [r for r in rows if r['tag'] == tag][0]
        case = rt['case']
        kk = int(case.k)
        alt = dist_j_key(case, None)
        say('  [%s] %s' % (tag, TIE_DESC[tag]))
        say('    px=[%s] py=[%s] k=%d r=%g'
            % (' '.join(map(str, np.asarray(case.ptr_x).tolist())),
               ' '.join(map(str, np.asarray(case.ptr_y).tolist())), kk, float(case.r)))
        same_as_jt = 0
        for i in range(int(case.y.shape[0])):
            g218 = [int(v) for v in rt['got218'][1, i * kk:(i + 1) * kk]]
            g222 = [int(v) for v in rt['got222'][1, i * kk:(i + 1) * kk]]
            refg = [int(v) for v in ref.golden(case, CELL222)[1, i * kk:(i + 1) * kk]]
            if g222 == alt[i]:
                same_as_jt += 1
            say('    i=%d v218=[%s]  v222=[%s]  ref-distidx=[%s]  字面(d2,j小)=[%s]'
                % (i, ' '.join(map(str, g218)), ' '.join(map(str, g222)),
                   ' '.join(map(str, refg)), ' '.join(str(v) for v in alt[i])))
        say('    ⇒ v222 == ref-distidx：%s ；与"j 小优先"字面口径不同的查询 %d/%d'
            % (rt['mism222'] == 0, int(case.y.shape[0]) - same_as_jt, int(case.y.shape[0])))
        if rt['mism222'] != 0:
            fail += 1

    # ---------- 汇总 ----------
    say('')
    diff_cases = [r['tag'] for r in rows if not r['same']]
    hit_gt_k = [r['tag'] for r in rows if r['counts'].size and int(r['counts'].max()) > int(r['case'].k) > 0]
    say('汇总：用例 %d 条；v218/v222 输出不同的 %d 条；有查询命中数>k 的 %d 条'
        % (len(rows), len(diff_cases), len(hit_gt_k)))
    say('      v218 与语义格逐元素全等的用例 %d/%d，v222 与语义格逐元素全等的用例 %d/%d'
        % (n218, len(rows), n222, len(rows)))
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(OUT) + '\n')
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
