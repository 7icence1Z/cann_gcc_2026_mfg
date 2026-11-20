# -*- coding: utf-8 -*-
"""[v232] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

与 cell_diff / pre_submit 完全相同的 IO 通路：把 tools/radius_hostsim.py **逐字节**复制到
build/_v232_io/<tag>/tools/radius_hostsim.py —— hostsim 里 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe（互不覆盖）。
驱动：先 `--kernel ... --io-case c0 --io-out ... --io-bn 1 --keep` 编一次，再逐用例跑 exe。
env 照抄 build/_v230_ab.py：RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal
（hostsim 把 `a.seg = (a.bx > 1)` 烘进 exe，与 op_host/SetTiling 一致）。

A 组：**bx == 1** ⇒ args_.seg = (bx>1) 为假 ⇒ 被改的那 4 行**根本不执行** ⇒ 必须与 v218
      逐字节相同（含 ign=1、by>1、px==py、n≠m、k>n、r=0 —— 比任务书要求的更宽）。
B 组：bx ≥ 2 且 by ≥ 2 ⇒ 必须**真分岔**；并逐查询独立重算"从 px[b] 起"与"从 px[b+1] 起"
      的 first-K 环绕列表，证明分岔**只**来自起点挪一批。
C 组：退化（bx=0 / by=0 / k=0 / r=0 / n=0 / m=0 / k>n / n>m / m>n）⇒ rc=0、不越界
      （hostsim 32 B `424242` 哨兵）、结构自检 + **漏写自检**（hostsim 把 out 预填 777）。

产出：stdout + build/_v232_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v232_io')
LOG = os.path.join(ROOT, 'build', '_v232_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K232 = os.path.join(ROOT, 'ops', 'radius', 'v232-nextstart', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
CELL232 = 'wrap-nextstart-global-scan'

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
    的 token —— 用 '0'（单字符 hex，io_unhex 里 v.size() = 1/2 = 0）。字节数校验
    `xbuf.size() == N*D*isz` 仍然严格成立（0 == 0）。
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
def batch_of(i, py, by, bx):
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


def firstk_wrap(case, i, start):
    """独立复算 kernel 的环绕 first-K：从 start 起绕一圈，剔除原点 = start（= xb）。"""
    x, y = case.x, case.y
    n = int(x.shape[0])
    k = int(case.k)
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    b = batch_of(i, py, by, bx) if by > 0 else 0
    if b >= bx:
        return [-1] * k
    r2 = float(np.float32(case.r) * np.float32(case.r))
    out = []
    if r2 > 0.0:
        yb = int(py[b])
        s0 = start % n if n else 0
        for t in range(n):
            j = (s0 + t) % n
            if d2_f32(x, j, y, i) <= r2:
                if case.ignore_same and (j - start) == (i - yb):
                    continue
                out.append(j)
                if len(out) >= k:
                    break
    while len(out) < k:
        out.append(-1)
    return out


# ------------------------------------------------------------------ 主流程
def main():
    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    # ---- A 组：全部 bx == 1（seg 关），含 ign=1 / by>1 / px==py / n≠m / k>n / r=0
    A = [
        ('A1 bx=1 by=1 ign=0', gen(2321, 60, 20, 2, 1, 1, 8, 1.0, False)),
        ('A2 bx=1 by=1 px==py ign=1', gen(2322, 60, 20, 2, 1, 1, 8, 1.0, True)),
        ('A3 bx=1 by=1 ign=0 n!=m', gen(2323, 80, 24, 2, 1, 1, 4, 1.0, False)),
        ('A4 bx=1 by=1 ign=1 n>m', gen(2324, 100, 8, 2, 1, 1, 3, 1.2, True)),
        ('A5 bx=1 by=1 ign=0 m>n', gen(2325, 7, 40, 2, 1, 1, 4, 2.0, False)),
        ('A6 bx=1 by=1 ign=0 r=0', gen(2326, 40, 10, 2, 1, 1, 6, 0.0, False)),
        ('A7 bx=1 by=1 ign=0 k>n', gen(2327, 12, 6, 2, 1, 1, 32, 5.0, False)),
        ('A8 bx=1 by=3 ign=0 by>1 加固', gen(2328, 40, 30, 2, 1, 3, 4, 1.0, False)),
        ('A9 bx=1 by=2 ign=1 by>1 加固', gen(2329, 50, 24, 3, 1, 2, 5, 1.5, True)),
        ('A10 bx=1 by=1 x==y d=3 ign=1',
         mk_case(rand_points(2330, 30, 3), [0, 30], [0, 30], 1.4, 4, True)),
    ]
    # ---- B 组：bx>=2 且 by>=2
    B = [
        ('B1 bx=2 by=2 x==y dense ign=1',
         mk_case(rand_points(2341, 40, 2), [0, 20, 40], [0, 20, 40], 100.0, 4, True)),
        ('B2 bx=2 by=2 n!=m ign=1', gen(2342, 80, 24, 2, 2, 2, 4, 100.0, True)),
        ('B3 bx=2 by=2 m>n ign=0', gen(2343, 7, 100, 2, 2, 2, 4, 1.0, False)),
        ('B4 bx=5 by=5 n>m ign=0', gen(2344, 100, 8, 2, 5, 5, 3, 1.2, False)),
        ('B5 bx=2 by=3 d=3 ign=1', gen(2345, 50, 18, 3, 2, 3, 4, 1.6, True)),
        ('B6 bx=3 by=4 bx!=by ign=0', gen(2346, 64, 16, 2, 3, 4, 4, 1.0, False)),
        ('B7 bx=3 by=3 稀疏 k=2 r=0.4', gen(2347, 60, 20, 2, 3, 3, 2, 0.4, False)),
    ]
    # ---- C 组：退化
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
        ('C8 n>m (100/7) bx=2 by=2', gen(2358, 100, 7, 2, 2, 2, 4, 1.4, False)),
        ('C9 m>n (7/100) bx=2 by=2', gen(2359, 7, 100, 2, 2, 2, 4, 1.4, True)),
        ('C10 bx=0 by=0 双零', mk_case(rand_points(2360, 6, 2), [0], [0], 1.0, 3, False,
                                       y=rand_points(2360 + 977, 4, 2))),
    ]

    say('=' * 104)
    say('[v232] A/B/C 三组亲测 —— 真 kernel（私有 IO 根 build/_v232_io/<tag>/，不碰共享 build/radius_io.exe）')
    say('=' * 104)
    say('ref  md5=%s   MATRIX=%d 格' % (md5(REF_PY), len(REF.MATRIX)))
    say('v218 kernel md5=%s  (%d B)' % (md5(K218), os.path.getsize(K218)))
    say('v232 kernel md5=%s  (%d B)' % (md5(K232), os.path.getsize(K232)))
    say('env  RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal  ⇒ a.seg = (a.bx > 1)')
    say('')

    r218, hs218 = private_root('v218')
    first = os.path.join(work, 'boot.txt')
    REF.dump_case(A[0][1], first)
    exe218 = build_exe(r218, hs218, K218, first, 'v218')
    r232, hs232 = private_root('v232')
    exe232 = build_exe(r232, hs232, K232, first, 'v232')
    say('')

    results = {'A': [], 'B': [], 'C': []}

    # ---------------- A
    say('=' * 104)
    say('A 组：bx == 1 ⇒ args_.seg = (bx>1) 为假 ⇒ 改动块不执行 ⇒ 必须与 v218 **逐字节相同**')
    say('=' * 104)
    say('%-32s %-4s %-4s %-4s %-8s %-9s %-7s %s'
        % ('case', 'bx', 'by', 'k', 'rc218/232', 'bytes_eq', 'arr_eq', 'rc232 vs 本包语义格'))
    for tag, case in A:
        cp = os.path.join(work, 'A_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'A_%s_218.txt' % tag.split()[0])
        o232 = os.path.join(work, 'A_%s_232.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe232, cp, o232)
        b1 = open(o218, 'rb').read() if rc1 == 0 else b''
        b2 = open(o232, 'rb').read() if rc2 == 0 else b''
        byte_eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        px = np.asarray(case.ptr_x).reshape(-1)
        py = np.asarray(case.ptr_y).reshape(-1)
        bx, byv = px.size - 1, py.size - 1
        m232 = 'n/a'
        if rc2 == 0:
            a232 = REF.load_out(o232)
            if not (byv > 1 and bx == 1):
                m232 = int((a232 != REF.golden(case, CELL232)).sum())
            else:
                # bx==1 且 by>1：ref 的 wrap 格按 ptr_y 分批判 b>=bx ⇒ 全空，
                # 而 kernel 在 seg=false 时走全量扫 ⇒ 该 shape 无格可建模（见 v230 同款注记）
                m232 = 'n/a(格不建模)'
        say('%-32s %-4d %-4d %-4d %d/%d      %-9s %-7s %s'
            % (tag, bx, byv, int(case.k), rc1, rc2, byte_eq, byte_eq, m232))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        results['A'].append((tag, byte_eq, rc1, rc2, m232))
    say('')
    say('A 组小结：byte_eq = %d/%d （全部用例 rc=0）'
        % (sum(1 for r in results['A'] if r[1]), len(results['A'])))

    # ---------------- B
    say('')
    say('=' * 104)
    say('B 组：bx ≥ 2 且 by ≥ 2 ⇒ 必须**真分岔**；并复算"起点 = px[b]" vs "起点 = px[b+1]"')
    say('=' * 104)
    for tag, case in B:
        cp = os.path.join(work, 'B_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'B_%s_218.txt' % tag.split()[0])
        o232 = os.path.join(work, 'B_%s_232.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe232, cp, o232)
        a218 = REF.load_out(o218)
        a232 = REF.load_out(o232)
        diff = int((a218 != a232).sum())
        n = int(case.x.shape[0])
        px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
        py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
        bx, byv, k = px.size - 1, py.size - 1, int(case.k)
        m232 = int((a232 != REF.golden(case, CELL232)).sum())
        m218 = int((a218 != REF.golden(case, CELL218)).sum())
        say('')
        say('-' * 104)
        say('%s   n=%d m=%d d=%d k=%d r=%g ign=%d  ptr_x=%s ptr_y=%s'
            % (tag, n, int(case.y.shape[0]), case.x.shape[1], k, case.r,
               int(case.ignore_same), px.tolist(), py.tolist()))
        say('  rc218=%d rc232=%d   **分岔元素 = %d / %d**   v232 vs 本包格 = %d   v218 vs v218 格 = %d'
            % (rc1, rc2, diff, 2 * a218.size, m232, m218))
        shown = 0
        for i in range(int(case.y.shape[0])):
            b = batch_of(i, py, byv, bx)
            if b >= bx:
                continue
            g = a218[1, i * k:(i + 1) * k].tolist()
            w = a232[1, i * k:(i + 1) * k].tolist()
            if g == w:
                continue
            start218, start232 = int(px[b]), int(px[b + 1])
            n218 = firstk_wrap(case, i, start218)
            n232 = firstk_wrap(case, i, start232)
            say('  i=%-3d b=%-2d 起点: v218=px[%d]=%-3d  v232=px[%d]=%-3d | '
                '独立复算一致: v218=%s v232=%s'
                % (i, b, b, start218, b + 1, start232,
                   n218 == g, n232 == w))
            say('        row1: v218=%s' % (g,))
            say('        row1: v232=%s   （从 %d 起环绕，第 %d 批整段被推到末尾）'
                % (w, start232, b))
            shown += 1
            if shown >= 3:
                break
        results['B'].append((tag, diff, m232, m218, rc1, rc2))
    say('')
    say('B 组小结：%d 条全部真分岔（diff > 0）；v232 = 本包语义格 0 差；v218 = v218 格 0 差'
        % sum(1 for r in results['B'] if r[1] > 0))

    # ---------------- C
    say('')
    say('=' * 104)
    say('C 组：退化 ⇒ rc=0 / 不越界（32 B 424242 哨兵）/ 结构自检 + 漏写自检（out 预填 777）')
    say('=' * 104)
    say('%-28s %-9s %-8s %-9s %-8s %-8s %-6s %s'
        % ('case', 'rc218/232', '2E', 'sz232', '777残留', 'struct', 'eq218', 'note'))
    for tag, case in C:
        cp = os.path.join(work, 'C_%s.txt' % tag.split()[0])
        dump_case_raw(case, cp)          # bx/by/n/m 任一为 0 都能写
        o218 = os.path.join(work, 'C_%s_218.txt' % tag.split()[0])
        o232 = os.path.join(work, 'C_%s_232.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe232, cp, o232)
        sz = os.path.getsize(o232) if (rc2 == 0 and os.path.exists(o232)) else -1
        n = int(case.x.shape[0])
        E = int(case.y.shape[0]) * int(case.k)
        a232 = REF.load_out(o232) if rc2 == 0 else None
        sok, sreason = (False, 'rc!=0')
        cnt777 = -1
        if a232 is not None:
            cnt777 = int((a232 == 777).sum())
            sok, sreason = struct_ok(a232, n, int(case.k))
        eq = None
        if rc1 == 0 and rc2 == 0:
            a218 = REF.load_out(o218)
            eq = bool(a218.shape == a232.shape and np.array_equal(a218, a232))
        note = ''
        if int(case.k) == 0:
            note = 'k=0 ⇒ E=0，无槽位'
        elif case.r <= 0:
            z = int((a232[0] == -1).sum()) if a232 is not None else -1
            note = 'r=0 ⇒ 全空，空槽 %d/%d' % (z, E)
        elif n == 0:
            z = int((a232[0] == -1).sum()) if a232 is not None else -1
            note = 'n=0 ⇒ 全空，空槽 %d/%d' % (z, E)
        elif int(case.y.shape[0]) == 0:
            note = 'm=0 ⇒ E=0'
        if not sok:
            note += ' !! ' + sreason
        if e1 or e2:
            note += ' stderr %r %r' % (e1, e2)
        say('%-28s %d/%d      %-8d %-9d %-8d %-8s %-6s %s'
            % (tag, rc1, rc2, E, sz, cnt777, sok, eq, note))
        results['C'].append((tag, rc1, rc2, cnt777, sok, eq, note))

    # ---------------- 汇总
    say('')
    say('=' * 104)
    say('汇总')
    say('=' * 104)
    a_all = all(r[1] for r in results['A'])
    a_rc = all(r[2] == 0 and r[3] == 0 for r in results['A'])
    a_ref = all((r[4] == 0) for r in results['A'] if isinstance(r[4], int))
    b_div = all(r[1] > 0 for r in results['B'])
    b_ref = all(r[2] == 0 for r in results['B'])
    b_218 = all(r[3] == 0 for r in results['B'])
    c_rc = all(r[1] == 0 and r[2] == 0 for r in results['C'])
    c_struct = all(r[4] for r in results['C'])
    c_777 = all(r[3] == 0 for r in results['C'])
    say('A 全部 byte_eq（逐字节 = v218）      : %s  (%d/%d)'
        % (a_all, sum(1 for r in results['A'] if r[1]), len(results['A'])))
    say('A 全部 rc=0                          : %s' % a_rc)
    say('A 每条 = 本包语义格 0 差            : %s  (%d 条不可建模已排除)'
        % (a_ref, sum(1 for r in results['A'] if not isinstance(r[4], int))))
    say('B 每条都真分岔 (diff > 0)            : %s  (%d/%d)'
        % (b_div, sum(1 for r in results['B'] if r[1] > 0), len(results['B'])))
    say('B v232 每条 = 本包语义格 0 差        : %s' % b_ref)
    say('B v218 每条 = v218 语义格 0 差        : %s' % b_218)
    say('C 全部 rc=0（哨兵未被踩）            : %s' % c_rc)
    say('C 结构自检全部通过                  : %s' % c_struct)
    say('C 无 777 残留（无漏写槽）            : %s' % c_777)
    fail = 0
    for cond, name in ((a_all, 'A byte-identical'), (a_rc, 'A rc'),
                       (a_ref, 'A ref'), (b_div, 'B diverge'),
                       (b_ref, 'B ref'), (b_218, 'B ref218'),
                       (c_rc, 'C no-crash'), (c_struct, 'C struct'),
                       (c_777, 'C no-miss')):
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
