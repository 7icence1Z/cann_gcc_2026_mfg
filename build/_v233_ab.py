# -*- coding: utf-8 -*-
"""[v233] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

与 cell_diff / pre_submit 完全相同的 IO 通路：把 tools/radius_hostsim.py **逐字节**复制到
build/_v233_io/<tag>/tools/radius_hostsim.py —— hostsim 里 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe（互不覆盖）。
env 照抄 build/_v230_ab.py / _v232_ab.py：RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal
（hostsim 把 `a.seg = (a.bx > 1)` 烘进 exe，与 op_host/SetTiling 一致）。

本包与 v232 的**关键差别**（NOTES §1.2 / §4.5 会写）：
  v232 的单变量藏在 `if (a.seg)` 里 ⇒ `bx == 1` 是**构造性**的逐位相同；
  v233 的单变量在**扫描循环本体**里 ⇒ `bx == 1` **不**保证相同，真正的不变量是
  「每条查询的命中数 cnt <= K」。所以
    A 组 = `bx == 1` 且 `ignSame == 0` 且**实测 max_hits <= K** 的 9 条 ⇒ 必须与 v218 逐字节相同
         （其中包含 cnt == K 的边界条：cnt == K 时"后 K" = "前 K"，最后 k 个正好是全部）；
    B 组 = 命中稠密（cnt >> K）⇒ 必须**真分岔**，并逐查询用独立标量复算 `lastk_wrap` 验值；
    C 组 = 退化（k=0 / r=0 / bx=0 / by=0 / n=0 / m=0 / k>n / k=128 与 k=130 的缓冲上限边界）
         ⇒ rc=0、不越界（32 B `424242` 哨兵）、结构自检 + 漏写自检（out 预填 777）。

产出：stdout + build/_v233_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v233_io')
LOG = os.path.join(ROOT, 'build', '_v233_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K233 = os.path.join(ROOT, 'ops', 'radius', 'v233-lastk', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
CELL233 = 'wrap-attrlocal-global-scan-lastk'
CAP = 128          # kernel 里的 kRadiusLastKCap

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load_ref()


# ------------------------------------------------------------------ 私有 IO
def private_root(tag):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def env_ok():
    e = dict(os.environ)
    e['RADIUS_SEG'] = '1'
    e['RADIUS_BXMODE'] = '1'
    e['RADIUS_POLICY'] = 'suffixlocal'
    e['PYTHONIOENCODING'] = 'utf-8'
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
        say((p.stdout or '')[-3000:])
        say((p.stderr or '')[-3000:])
        raise SystemExit(2)
    say('[build] %-5s exe=%s  kernel md5=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel)))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')[-600:]


# ------------------------------------------------------------------ 用例构造
def rand_points(seed, cnt, d, lo=0.0, hi=1.0):
    rng = np.random.default_rng(int(seed))
    return (rng.random((int(cnt), int(d))) * (hi - lo) + lo).astype(np.float32)


def mk_case(x, ptr_x, ptr_y, r, k, ign, y=None, dtype='f32'):
    x = np.ascontiguousarray(x, dtype=np.float32)
    y = x.copy() if y is None else np.ascontiguousarray(y, dtype=np.float32)
    return REF.CASE(x=x, y=y, r=float(r), k=int(k),
                    ptr_x=np.asarray(ptr_x, dtype=np.int64).reshape(-1),
                    ptr_y=np.asarray(ptr_y, dtype=np.int64).reshape(-1),
                    ignore_same=bool(ign), dtype=dtype)


def gen(seed, n, m, d, bx, by, k, r, ign, dtype='f32'):
    return REF.gen_case(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                        ignore_same=ign, dtype=dtype)


def dump_case_raw(case, path):
    """手写 7 行用例：BX=0 / BY=0 / N=0 / M=0 也能写（ref 的 dump_case 会拒）。

    注意：C 端 io_tok() 会跳过空白，所以"空数组"不能写成空行，要写一个**解出来 0 字节**
    的 token —— 用 '0'（单字符 hex，io_unhex 里 v.size() = 1/2 = 0）。
    """
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, d = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    hx = x.astype('<f4').tobytes().hex() or '0'
    hy = y.astype('<f4').tobytes().hex() or '0'
    lines = [
        '%d %d %d %d %d f32' % (n, m, d, int(case.k), 1 if case.ignore_same else 0),
        float(case.r).hex(),
        '%d %d' % (px.size - 1, py.size - 1),
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        hx,
        hy,
    ]
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def struct_ok(a, n, k):
    """空槽成对 (-1,-1)；非空槽 row0 == i = slot//k、row1 ∈ [0,n)；不许有未写哨兵 777。"""
    if a.shape[0] != 2:
        return False, 'shape'
    e = a.shape[1]
    if e and k > 0 and e % k != 0:
        return False, 'E%k'
    if e and (a == 777).any():
        return False, '漏写哨兵 777 残留 %d 个' % int((a == 777).sum())
    for s in range(e):
        r0, r1 = int(a[0, s]), int(a[1, s])
        if r0 == -1:
            if r1 != -1:
                return False, 'slot%d 空槽不成对 (%d,%d)' % (s, r0, r1)
            continue
        if k <= 0 or r0 != s // k:
            return False, 'slot%d row0=%d != i=%d' % (s, r0, (s // k if k else -1))
        if not (0 <= r1 < n):
            return False, 'slot%d row1=%d 越界' % (s, r1)
    return True, ''


# ------------------------------------------------------------------ kernel 语义复算
def batch_of(i, py, by):
    b = 0
    while (b + 1) < by and py[b + 1] <= i:
        b += 1
    return b


def d2_f32(x, j, y, i):
    acc = np.float32(0.0)
    for dd in range(x.shape[1]):
        t = np.float32(x[j, dd]) - np.float32(y[i, dd])
        acc = np.float32(acc + np.float32(t * t))
    return float(acc)


def hits_wrap(case, i, start):
    """一条查询在环绕池里的**全部**命中（扫描序），剔除原点 = start（= kernel 的 xb）。"""
    x, y = case.x, case.y
    n = int(x.shape[0])
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    b = batch_of(i, py, by) if by > 0 else 0
    if b >= bx:
        return []
    r2 = float(np.float32(case.r) * np.float32(case.r))
    if not (r2 > 0.0):
        return []
    yb = int(py[b])
    s0 = start % n if n else 0
    out = []
    for t in range(n):
        j = (s0 + t) % n
        if d2_f32(x, j, y, i) <= r2:
            if case.ignore_same and (j - start) == (i - yb):
                continue
            out.append(j)
    return out


def start_of(case, i):
    """kernel 真正用的环绕起点：seg 关（bx == 1）时 xb = 0，否则 xb = px[b]。"""
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    if bx <= 1:
        return 0
    b = batch_of(i, py, by) if by > 0 else 0
    return 0 if b >= bx else int(px[b])


def lastk(case, i):
    """独立复算 kernel 的 "hits[-k:]"：命中全收（不早退），留最后 k 个，尾部补 -1。"""
    k = int(case.k)
    h = hits_wrap(case, i, start_of(case, i))
    keep = h[-k:] if k > 0 else []
    out = list(keep)
    while len(out) < k:
        out.append(-1)
    return out


def max_hits(case):
    m = int(case.y.shape[0])
    best = 0
    for i in range(m):
        best = max(best, len(hits_wrap(case, i, start_of(case, i))))
    return best


# ------------------------------------------------------------------ 主流程
def main():
    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    # ---- A 组：bx == 1、ign == 0，且**实测 max_hits <= K** ⇒ 与 v218 逐字节相同
    # r 由 build/_v233_pick.py 扫网格选出（取满足 max_hits <= K 的**最大** r）：
    # A2/A3/A4/A7/A8 落在贴边格 max_hits == K（此时"后 K" == "前 K" == 全部命中，
    # 正是本包不变量的边界，必须仍然逐位相同）；A5/A6/A9 用 r 拉满但 K >= n。
    A = [
        ('A1 bx=1 r=.15 k=8 mh=7', gen(2331, 60, 20, 2, 1, 1, 8, 0.15, False)),
        ('A2 bx=1 r=.09 k=4 mh=4', gen(2332, 80, 24, 2, 1, 1, 4, 0.09, False)),
        ('A3 bx=1 d=3 r=.36 k=6 mh=6', gen(2333, 40, 10, 3, 1, 1, 6, 0.36, False)),
        ('A4 bx=1 n=100 r=.08 k=4 mh=4', gen(2334, 100, 8, 2, 1, 1, 4, 0.08, False)),
        ('A5 bx=1 m>n r=2.99 k=8>=n', gen(2335, 7, 40, 2, 1, 1, 8, 2.99, False)),
        ('A6 bx=1 r=2.99 k=32>=n', gen(2336, 12, 6, 2, 1, 1, 32, 2.99, False)),
        ('A7 bx=1 r=.22 k=6 mh=6', gen(2337, 40, 10, 2, 1, 1, 6, 0.22, False)),
        ('A8 bx=1 x==y r=.11 k=5 mh=5',
         mk_case(rand_points(2338, 50, 2), [0, 50], [0, 50], 0.11, 5, False)),
        ('A9 bx=1 n=3 r=2.99 k=4>=n', gen(2339, 3, 5, 2, 1, 1, 4, 2.99, False)),
    ]
    # ---- B 组：命中稠密（cnt >> K）⇒ 必须真分岔
    B = [
        ('B1 bx=1 by=1 稠密 r=2 k=4', gen(2341, 60, 20, 2, 1, 1, 4, 2.00, False)),
        ('B2 bx=2 by=2 x==y 稠密 ign=1',
         mk_case(rand_points(2342, 40, 2), [0, 20, 40], [0, 20, 40], 100.0, 4, True)),
        ('B3 bx=2 by=2 n!=m ign=1 稠密', gen(2343, 80, 24, 2, 2, 2, 4, 100.0, True)),
        ('B4 bx=5 by=5 n>m k=3', gen(2344, 100, 8, 2, 5, 5, 3, 1.40, False)),
        ('B5 bx=2 by=3 d=3 稠密 ign=1', gen(2345, 50, 18, 3, 2, 3, 4, 100.0, True)),
        ('B6 bx=3 by=4 bx!=by 稠密', gen(2346, 64, 16, 2, 3, 4, 4, 100.0, False)),
        ('B7 bx=3 by=3 半稀疏 k=2 r=0.6', gen(2347, 60, 20, 2, 3, 3, 2, 0.60, False)),
    ]
    # ---- C 组：退化 + 缓冲上限边界
    C = [
        ('C1 k=0 (E=0)', gen(2351, 10, 5, 2, 1, 1, 0, 1.0, False)),
        ('C2 r=0 ⇒ 全 (-1,-1)', gen(2352, 40, 10, 2, 2, 2, 6, 0.0, False)),
        ('C3 bx=0 (ptr_x=[0])',
         mk_case(rand_points(2353, 10, 2), [0], [0, 5], 1.0, 4, False,
                 y=rand_points(2353 + 977, 5, 2))),
        ('C4 by=0 (ptr_y=[0])',
         mk_case(rand_points(2354, 10, 2), [0, 5, 10], [0], 1.0, 4, False,
                 y=rand_points(2354 + 977, 5, 2))),
        ('C5 n=0 (m=5,k=4)', mk_case(np.zeros((0, 2), np.float32), [0], [0, 5],
                                     1.0, 4, False, y=rand_points(2355, 5, 2))),
        ('C6 m=0 (n=10,k=4)', mk_case(rand_points(2356, 10, 2), [0, 5, 10], [0],
                                     1.0, 4, False, y=np.zeros((0, 2), np.float32))),
        ('C7 k>n (n=5,m=6,k=32)', gen(2357, 5, 6, 2, 2, 2, 32, 5.0, False)),
        ('C8 k=128 = 缓冲上限（新路径）', gen(2358, 150, 3, 2, 1, 1, CAP, 9.0, False)),
        ('C9 k=130 > 缓冲上限（回退 first-K）', gen(2359, 150, 3, 2, 1, 1, CAP + 2, 9.0, False)),
        ('C10 bx=0 by=0 双零', mk_case(rand_points(2360, 6, 2), [0], [0], 1.0, 3, False,
                                       y=rand_points(2360 + 977, 4, 2))),
        ('C11 n=1 m=4 k=1 单点', gen(2361, 1, 4, 2, 1, 1, 1, 9.0, False)),
        ('C12 fp16 d=3 稠密', gen(2362, 50, 12, 3, 2, 2, 4, 100.0, False, dtype='f16')),
    ]

    say('=' * 104)
    say('[v233] A/B/C 三组亲测 —— 真 kernel（私有 IO 根 build/_v233_io/<tag>/，不碰共享 build/radius_io.exe）')
    say('=' * 104)
    say('ref  md5=%s   MATRIX=%d 格' % (md5(REF_PY), len(REF.MATRIX)))
    say('v218 kernel md5=%s  (%d B)' % (md5(K218), os.path.getsize(K218)))
    say('v233 kernel md5=%s  (%d B)' % (md5(K233), os.path.getsize(K233)))
    say('env  RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal  ⇒ a.seg = (a.bx > 1)')
    say('')
    say('本包的不变量（与 v232 不同！）：v233 与 v218 的**唯一**分岔条件是'
        '「某条查询命中数 cnt > K」；')
    say('   cnt <= K ⇒ 后 K 个 == 前 K 个 == 全部命中，两包逐位相同。'
        'A 组就是按这个不变量筛的（实测 max_hits）。')
    say('')

    r218, hs218 = private_root('v218')
    first = os.path.join(work, 'boot.txt')
    REF.dump_case(A[0][1], first)
    exe218 = build_exe(r218, hs218, K218, first, 'v218')
    r233, hs233 = private_root('v233')
    exe233 = build_exe(r233, hs233, K233, first, 'v233')
    say('')

    results = {'A': [], 'B': [], 'C': []}

    # ---------------- A
    say('=' * 104)
    say('A 组：bx == 1 且 ign == 0，且**实测 max_hits <= K** ⇒ 必须与 v218 **逐字节相同**')
    say('=' * 104)
    say('%-30s %-4s %-9s %-4s %-9s %-9s %s'
        % ('case', 'bx', 'max_hits', 'k', 'rc218/233', 'byte_eq', 'v233 vs 本包语义格'))
    for tag, case in A:
        cp = os.path.join(work, 'A_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'A_%s_218.txt' % tag.split()[0])
        o233 = os.path.join(work, 'A_%s_233.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe233, cp, o233)
        b1 = open(o218, 'rb').read() if rc1 == 0 else b''
        b2 = open(o233, 'rb').read() if rc2 == 0 else b''
        byte_eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        px = np.asarray(case.ptr_x).reshape(-1)
        py = np.asarray(case.ptr_y).reshape(-1)
        bx, byv = px.size - 1, py.size - 1
        mh = max_hits(case)
        m233 = 'n/a'
        if rc2 == 0:
            a233 = REF.load_out(o233)
            if not (byv > 1 and bx == 1):
                m233 = int((a233 != REF.golden(case, CELL233)).sum())
            else:
                # bx==1 且 by>1：ref 的 wrap 格按 ptr_y 分批判 b>=bx ⇒ 全空，
                # 而 kernel 在 seg=false 时走全量扫 ⇒ 该 shape 无格可建模（v230/v232 同款注记）
                m233 = 'n/a(格不建模)'
        say('%-30s %-4d %-9d %-4d %d/%d      %-9s %s'
            % (tag, bx, mh, int(case.k), rc1, rc2, byte_eq, m233))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        results['A'].append((tag, byte_eq, rc1, rc2, m233, mh, int(case.k)))
    say('')
    say('A 组小结：byte_eq = %d/%d （全部 max_hits <= K：%s）'
        % (sum(1 for r in results['A'] if r[1]), len(results['A']),
           all(r[5] <= r[6] for r in results['A'])))

    # ---------------- B
    say('')
    say('=' * 104)
    say('B 组：命中稠密（cnt >> K）⇒ 必须**真分岔**；并逐查询用独立标量复算 hits[-k:] 验值')
    say('=' * 104)
    for tag, case in B:
        cp = os.path.join(work, 'B_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'B_%s_218.txt' % tag.split()[0])
        o233 = os.path.join(work, 'B_%s_233.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe233, cp, o233)
        a218 = REF.load_out(o218)
        a233 = REF.load_out(o233)
        diff = int((a218 != a233).sum())
        n = int(case.x.shape[0])
        px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
        py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
        bx, byv, k = px.size - 1, py.size - 1, int(case.k)
        m233 = int((a233 != REF.golden(case, CELL233)).sum())
        m218 = int((a218 != REF.golden(case, CELL218)).sum())
        okk = 0
        nq = int(case.y.shape[0])
        for i in range(nq):
            if a233[1, i * k:(i + 1) * k].tolist() == lastk(case, i):
                okk += 1
        say('')
        say('-' * 104)
        say('%s   n=%d m=%d d=%d k=%d r=%g ign=%d  ptr_x=%s ptr_y=%s'
            % (tag, n, int(case.y.shape[0]), case.x.shape[1], k, case.r,
               int(case.ignore_same), px.tolist(), py.tolist()))
        say('  rc218=%d rc233=%d   **分岔元素 = %d / %d**   v233 vs 本包格 = %d   '
            'v218 vs v218 格 = %d   独立复算 hits[-k:] 一致 = %d/%d'
            % (rc1, rc2, diff, 2 * a218.size, m233, m218, okk, nq))
        shown = 0
        for i in range(nq):
            g = a218[1, i * k:(i + 1) * k].tolist()
            w = a233[1, i * k:(i + 1) * k].tolist()
            if g == w:
                continue
            h = hits_wrap(case, i, start_of(case, i))
            say('  i=%-3d 命中 %d 个 > K=%d  起点=%d' % (i, len(h), k, start_of(case, i)))
            say('        v218 前 K : %s' % (g,))
            say('        v233 后 K : %s   （= hits[-%d:]，独立复算 %s）'
                % (w, k, '一致' if w == lastk(case, i) else '不一致'))
            shown += 1
            if shown >= 3:
                break
        results['B'].append((tag, diff, m233, m218, rc1, rc2, okk == nq))
    say('')
    say('B 组小结：%d 条全部真分岔（diff > 0）；v233 = 本包语义格 0 差；v218 = v218 格 0 差'
        % sum(1 for r in results['B'] if r[1] > 0))

    # ---------------- C
    say('')
    say('=' * 104)
    say('C 组：退化 + 缓冲上限边界 ⇒ rc=0 / 不越界（32 B 424242 哨兵）/ 结构自检 + 漏写自检')
    say('=' * 104)
    say('%-34s %-9s %-7s %-8s %-8s %-7s %-7s %s'
        % ('case', 'rc218/233', '2E', '777残留', 'struct', 'eq218', 'ref', 'note'))
    for tag, case in C:
        cp = os.path.join(work, 'C_%s.txt' % tag.split()[0])
        dump_case_raw(case, cp)          # bx/by/n/m 任一为 0 都能写
        o218 = os.path.join(work, 'C_%s_218.txt' % tag.split()[0])
        o233 = os.path.join(work, 'C_%s_233.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe233, cp, o233)
        n = int(case.x.shape[0])
        E = int(case.y.shape[0]) * int(case.k)
        a233 = REF.load_out(o233) if rc2 == 0 else None
        sok, sreason = (False, 'rc!=0')
        cnt777 = -1
        if a233 is not None:
            cnt777 = int((a233 == 777).sum())
            sok, sreason = struct_ok(a233, n, int(case.k))
        eq = None
        mref = 'n/a'
        if rc1 == 0 and rc2 == 0:
            a218 = REF.load_out(o218)
            eq = bool(a218.shape == a233.shape and np.array_equal(a218, a233))
            if int(case.k) > 0 and int(case.k) <= CAP:
                mref = int((a233 != REF.golden(case, CELL233)).sum())
        note = ''
        k = int(case.k)
        if k == 0:
            note = 'k=0 ⇒ E=0，无槽位'
        elif case.r <= 0:
            z = int((a233[0] == -1).sum()) if a233 is not None else -1
            note = 'r=0 ⇒ 全空，空槽 %d/%d' % (z, E)
        elif n == 0:
            z = int((a233[0] == -1).sum()) if a233 is not None else -1
            note = 'n=0 ⇒ 全空，空槽 %d/%d' % (z, E)
        elif int(case.y.shape[0]) == 0:
            note = 'm=0 ⇒ E=0'
        elif k > CAP:
            note = 'k=%d > %d ⇒ 走 v218 first-K 回退（**与 ref 格故意不同**，见 NOTES §1.3）' % (k, CAP)
        elif np.asarray(case.ptr_x).size - 1 <= 1 and k >= n:
            note = 'k >= n ⇒ 恒等于 first-K'
        if not sok:
            note += ' !! ' + sreason
        if e1 or e2:
            note += ' stderr %r %r' % (e1, e2)
        say('%-34s %d/%d      %-7d %-8d %-8s %-7s %-7s %s'
            % (tag, rc1, rc2, E, cnt777, sok, eq, mref, note))
        results['C'].append((tag, rc1, rc2, cnt777, sok, eq, mref, note, k))

    # ---------------- 汇总
    say('')
    say('=' * 104)
    say('汇总')
    say('=' * 104)
    a_all = all(r[1] for r in results['A'])
    a_rc = all(r[2] == 0 and r[3] == 0 for r in results['A'])
    a_inv = all(r[5] <= r[6] for r in results['A'])
    a_ref = all((r[4] == 0) for r in results['A'] if isinstance(r[4], int))
    b_div = all(r[1] > 0 for r in results['B'])
    b_ref = all(r[2] == 0 for r in results['B'])
    b_218 = all(r[3] == 0 for r in results['B'])
    b_ind = all(r[6] for r in results['B'])
    c_rc = all(r[1] == 0 and r[2] == 0 for r in results['C'])
    c_struct = all(r[4] for r in results['C'])
    c_777 = all(r[3] == 0 for r in results['C'])
    c_ref = all((r[6] == 0) for r in results['C'] if isinstance(r[6], int))
    say('A 全部 byte_eq（逐字节 = v218）      : %s  (%d/%d)'
        % (a_all, sum(1 for r in results['A'] if r[1]), len(results['A'])))
    say('A 全部 rc=0                          : %s' % a_rc)
    say('A 全部 max_hits <= K（不变量成立）   : %s' % a_inv)
    say('A 每条 = 本包语义格 0 差             : %s' % a_ref)
    say('B 每条都真分岔 (diff > 0)            : %s  (%d/%d)'
        % (b_div, sum(1 for r in results['B'] if r[1] > 0), len(results['B'])))
    say('B v233 每条 = 本包语义格 0 差        : %s' % b_ref)
    say('B v218 每条 = v218 语义格 0 差        : %s' % b_218)
    say('B 每条独立标量复算 hits[-k:] 全一致   : %s' % b_ind)
    say('C 全部 rc=0（哨兵未被踩）            : %s' % c_rc)
    say('C 结构自检全部通过                   : %s' % c_struct)
    say('C 无 777 残留（无漏写槽）            : %s' % c_777)
    say('C k<=128 的用例 = 本包语义格 0 差    : %s' % c_ref)
    fail = 0
    for cond, name in ((a_all, 'A byte-identical'), (a_rc, 'A rc'), (a_inv, 'A invariant'),
                       (a_ref, 'A ref'), (b_div, 'B diverge'),
                       (b_ref, 'B ref'), (b_218, 'B ref218'), (b_ind, 'B independent'),
                       (c_rc, 'C no-crash'), (c_struct, 'C struct'),
                       (c_777, 'C no-miss'), (c_ref, 'C ref')):
        if not cond:
            fail += 1
            say('  !! 未通过：%s' % name)
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
