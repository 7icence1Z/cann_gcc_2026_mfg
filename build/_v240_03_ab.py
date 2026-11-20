# -*- coding: utf-8 -*-
"""[v240] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

本包与 v232/v233/v234 有一个**结构性差别**：唯一改动在 `op_host/radius.cpp`，
而 hostsim 的 IO 驱动**自己装配** `a.r2`（`tools/radius_hostsim.py:337`：
`a.r2 = G_SEG ? ((c.r > 0.0f) ? (c.r * c.r) : 0.0f) : (c.r * c.r);`）
⇒ 不改驱动的话，v240 与 v218 在本地**必然逐位相同**（假绿，纪律 8.3 那种最危险的读数）。

所以这里做的是**忠实模拟 host 侧的那一行**：
  · v218 侧 exe：驱动**原样**（`a.r2 = r*r`，等于 v218 的 `tiling->r2 = (r>0) ? r*r : 0`）；
  · v240 侧 exe：驱动改成 `a.r2 = (c.r > 0.0f) ? c.r : 0.0f;`
    —— **表达式与 v240 的 `tiling->r2 = (r > 0.0f) ? r : 0.0f;` 逐字符同构**，
    且两侧 exe 用**同一份 kernel 源码**（v240 的 kernel 与 v218 逐字节相同，脚本内断言 md5）。
  · 驱动只改 1 行，脚本内断言"改前 1 处命中 / 改后 0 处残留"，并打印两份驱动的 md5 与那一行。

⇒ A/B 的结论是"**若 host 传 r2 = r 会怎样**"，而"host 真的传 r2 = r"由 §2 的逐行 diff 与
   门禁里的静态断言（`op_host/radius.cpp` 里 `(r * r)` 已不存在）保证。

分组：
  A：**r == 1.0** 的 8 条（bx=by=1 / by≥2 / f16 / k>n / 多批 / k=128）
     ⇒ 1.0 == 1.0*1.0，两侧 r2 完全相同 ⇒ 必须与 v218 **逐字节相同**（"用例 1 安全"的实证）；
  B：**r ≠ 1.0** 的 5 条（0.5 / 2.0 / 2.5 / 4.0 / 0.5+d3）
     ⇒ 必须**真分岔**（分岔元素 > 0），并打印两侧命中数；再用 numpy 独立复算 `d2 <= r` 的命中集核对 v240；
  C：退化（r=0 / r=1e-6 / r=1e9 / bx=0 / by=0 / n=0 / m=0 / k=0 / r<0 / 双零）⇒ rc 全 0、结构自检。

产出：stdout + build/_v240_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v240_io')
LOG = os.path.join(ROOT, 'build', '_v240_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K240 = os.path.join(ROOT, 'ops', 'radius', 'v240-rnoquad', 'op_kernel', 'radius.cpp')
KERNEL_MD5_218 = 'B2B1D4F8AA337BFDFD45E0F6627F824A'
CELL = 'wrap-attrlocal-global-scan'          # kernel 侧语义（未变）

# hostsim 驱动里装配 a.r2 的那一行（v218 口径）与 v240 的镜像
R2_OLD = '        a.r2 = G_SEG ? ((c.r > 0.0f) ? (c.r * c.r) : 0.0f) : (c.r * c.r);'
R2_NEW = '        a.r2 = (c.r > 0.0f) ? c.r : 0.0f;'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(p):
    with open(p, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load_ref()


# ------------------------------------------------------------------ 私有 IO
def private_root(tag, rnoquad):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    txt = io.open(dst, encoding='utf-8', newline='').read()
    if rnoquad:
        assert txt.count(R2_OLD) == 1, 'R2_OLD 锚点 %d 处（应 1）' % txt.count(R2_OLD)
        txt = txt.replace(R2_OLD, R2_NEW)
        assert txt.count(R2_OLD) == 0 and txt.count(R2_NEW) == 1
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(txt)
    assert b'\r' not in open(dst, 'rb').read()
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
    say('[build] %-5s exe=%s  kernel md5=%s  driver md5=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel), md5(hs)))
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


def gen(seed, n, m, d, bx, by, k, r, ign, dtype='f32', lo=0.0, hi=1.0):
    if lo == 0.0 and hi == 1.0:
        return REF.gen_case(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                            ignore_same=ign, dtype=dtype)
    rng = np.random.default_rng(int(seed))
    # ⚠️ x 是点集（n 个点）、y 是查询集（m 个查询），两者行数不同 ⇒ 必须各自抽样
    x = (rng.random((int(n), int(d))) * (hi - lo) + lo).astype(np.float32)
    y = (rng.random((int(m), int(d))) * (hi - lo) + lo).astype(np.float32)
    spans = [(int(n) * t // int(bx), int(n) * (t + 1) // int(bx)) for t in range(int(bx))]
    px = [0] + [s[1] for s in spans]
    spansy = [(int(m) * t // int(by), int(m) * (t + 1) // int(by)) for t in range(int(by))]
    py = [0] + [s[1] for s in spansy]
    return mk_case(x, px, py, r, k, ign, y=y, dtype=dtype)


def dump_case_raw(case, path):
    """手写 7 行用例：BX=0 / BY=0 / N=0 / M=0 也能写（ref 的 dump_case 会拒）。"""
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


# ------------------------------------------------------------------ 独立复算（numpy）
def d2_f32(x, j, y, i):
    acc = np.float32(0.0)
    for dd in range(x.shape[1]):
        t = np.float32(x[j, dd]) - np.float32(y[i, dd])
        acc = np.float32(acc + np.float32(t * t))
    return float(acc)


def batch_of(i, py, by):
    b = 0
    while (b + 1) < by and py[b + 1] <= i:
        b += 1
    return b


def start_of(case, i):
    """kernel 真正用的环绕起点：seg 关（bx == 1）时 xb = 0，否则 xb = px[b]。"""
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    bx, by = px.size - 1, py.size - 1
    if bx <= 1:
        return 0, 0
    b = batch_of(i, py, by) if by > 0 else 0
    if b >= bx:
        return None, None            # 空窗 ⇒ 不写
    return int(px[b]), b


def expect_out(case, thr):
    """用 numpy 独立复算整个输出：环绕池 + 扫描序前 K + 未命中 (-1,-1)。

    thr 是**直接给的阈值**（v240 的 `d2 <= r`）；v218 口径等价于 thr = r*r。
    """
    k = int(case.k)
    m = int(case.y.shape[0])
    n = int(case.x.shape[0])
    out = np.full((2, m * k), -1, dtype=np.int64)
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    by = py.size - 1
    if k <= 0 or thr <= 0.0 or n == 0:
        return out
    for i in range(m):
        st, b = start_of(case, i)
        if st is None:
            continue
        yb = int(py[b])
        hits = []
        for t in range(n):
            j = (st + t) % n
            if case.ignore_same and (j - st) == (i - yb):
                continue
            if d2_f32(case.x, j, case.y, i) <= thr:
                hits.append(j)
                if len(hits) == k:
                    break
        for t, j in enumerate(hits):
            out[0, i * k + t] = i
            out[1, i * k + t] = j
    return out


def hits_count(a):
    return int((a[0] != -1).sum())


# ------------------------------------------------------------------ 主流程
def main():
    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    say('=' * 104)
    say('[v240] A / B / C —— 唯一变量 = host 的 r2（r*r -> r），kernel 与 v218 逐字节相同')
    say('=' * 104)
    kb = open(K240, 'rb').read()
    say('kernel      : %d B  md5=%s  %s'
        % (len(kb), md5(K240),
           '（= v218，未改动 ✅）' if md5(K240) == KERNEL_MD5_218 else '（❌ 与 v218 不同）'))
    assert md5(K240) == KERNEL_MD5_218
    htxt = io.open(HOSTSIM, encoding='utf-8', newline='').read()
    say('driver 原行 : %s' % R2_OLD.strip())
    say('driver 改后 : %s   ← 与 v240 的 op_host: set r2 = (r>0) ? r : 0 逐字符同构' % R2_NEW.strip())

    root218, hs218 = private_root('v218', False)
    root240, hs240 = private_root('v240', True)
    say('driver md5  : v218=%s   v240=%s' % (md5(hs218), md5(hs240)))

    # ---- 用例先就位（build_exe 需要一条 --io-case）----
    A = [
        ('A1 bx=by=1 d=2 k=8 r=1.0', gen(2401, 60, 20, 2, 1, 1, 8, 1.0, False)),
        ('A2 bx=by=1 d=3 f16 k=4 r=1.0', gen(2402, 80, 24, 3, 1, 1, 4, 1.0, False, dtype='f16')),
        ('A3 bx=1 by=2 k=4 r=1.0', gen(2403, 40, 20, 2, 1, 2, 4, 1.0, False)),
        ('A4 bx=1 by=1 k=32>n=5 r=1.0', gen(2404, 5, 6, 2, 1, 1, 32, 1.0, False)),
        ('A5 bx=2 by=2 k=4 r=1.0', gen(2405, 80, 24, 2, 2, 2, 4, 1.0, False)),
        ('A6 bx=3 by=3 d=2 f16 k=8 r=1.0', gen(2406, 60, 20, 2, 3, 3, 8, 1.0, False, dtype='f16')),
        ('A7 bx=5 by=5 k=3 r=1.0', gen(2407, 100, 8, 2, 5, 5, 3, 1.0, False)),
        ('A8 bx=by=1 k=128 r=1.0', gen(2408, 12, 6, 2, 1, 1, 128, 1.0, False)),
    ]
    B = [
        ('B1 bx=2 by=2 d=2 k=4 r=0.5', gen(2411, 80, 24, 2, 2, 2, 4, 0.5, False)),
        ('B2 bx=2 by=2 d=2 k=4 r=2.0 (点∈[0,4]²)', gen(2412, 80, 24, 2, 2, 2, 4, 2.0, False, lo=0.0, hi=4.0)),
        ('B3 bx=1 by=1 d=2 k=8 r=2.5 (点∈[0,4]²)', gen(2413, 60, 20, 2, 1, 1, 8, 2.5, False, lo=0.0, hi=4.0)),
        ('B4 bx=3 by=3 d=2 k=4 r=4.0 (点∈[0,4]²)', gen(2414, 90, 30, 2, 3, 3, 4, 4.0, False, lo=0.0, hi=4.0)),
        ('B5 bx=2 by=2 d=3 k=8 r=0.5', gen(2415, 50, 18, 3, 2, 2, 8, 0.5, False)),
    ]
    C = [
        ('C1 k=0 (E=0)', gen(2421, 10, 4, 2, 1, 1, 0, 1.0, False)),
        ('C2 r=0', gen(2422, 30, 8, 2, 1, 1, 4, 0.0, False)),
        ('C3 r=1e-6', gen(2423, 30, 8, 2, 1, 1, 4, 1e-6, False)),
        ('C4 r=1e9（全命中）', gen(2424, 30, 8, 2, 1, 1, 4, 1e9, False)),
        ('C5 r=-1（负半径，契约外）', gen(2425, 30, 8, 2, 1, 1, 4, -1.0, False)),
        ('C6 bx=0', mk_case(rand_points(2426, 20, 2), [0], [0, 20], 1.0, 4, False)),
        ('C7 by=0', mk_case(rand_points(2427, 20, 2), [0, 20], [0], 1.0, 4, False)),
        ('C8 n=0 (m=10)', mk_case(np.zeros((0, 2), np.float32), [0], [0, 10], 1.0, 4, False,
                                  y=rand_points(2428, 10, 2))),
        ('C9 m=0 (n=10)', mk_case(rand_points(2429, 10, 2), [0, 10], [0], 1.0, 4, False,
                                  y=np.zeros((0, 2), np.float32))),
        ('C10 bx=0 by=0', mk_case(rand_points(2430, 20, 2), [0], [0], 1.0, 4, False)),
    ]
    cp0 = os.path.join(work, 'A1.txt')
    REF.dump_case(A[0][1], cp0)
    exe218 = build_exe(root218, hs218, K240, cp0, 'v218')
    exe240 = build_exe(root240, hs240, K240, cp0, 'v240')
    say('')

    results = {'A': [], 'B': [], 'C': []}

    # ---------------- A ----------------
    say('=' * 104)
    say('A 组：**r == 1.0**（1.0 == 1.0*1.0 ⇒ 两侧 r2 完全相同）⇒ 必须与 v218 **逐字节相同**')
    say('=' * 104)
    say('%-32s %-3s %-3s %-4s %-4s %-9s %-9s %s'
        % ('case', 'bx', 'by', 'k', 'E', 'rc218/rc240', 'byte_eq', '命中数(218=240)'))
    for tag, case in A:
        nm = tag.split()[0]
        cp = os.path.join(work, 'A_%s.txt' % nm)
        REF.dump_case(case, cp)
        o1 = os.path.join(work, 'A_%s_218.txt' % nm)
        o2 = os.path.join(work, 'A_%s_240.txt' % nm)
        rc1, e1 = run_case(exe218, cp, o1)
        rc2, e2 = run_case(exe240, cp, o2)
        b1 = open(o1, 'rb').read() if rc1 == 0 else b''
        b2 = open(o2, 'rb').read() if rc2 == 0 else b''
        eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        a = REF.load_out(o2) if rc2 == 0 else None
        hh = hits_count(a) if a is not None else -1
        px = np.asarray(case.ptr_x).reshape(-1)
        py = np.asarray(case.ptr_y).reshape(-1)
        say('%-32s %-3d %-3d %-4d %-4d %d/%d      %-9s %d'
            % (tag, px.size - 1, py.size - 1, int(case.k), int(case.y.shape[0]) * int(case.k),
               rc1, rc2, eq, hh))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        results['A'].append((tag, eq, rc1, rc2, hh))
    say('')
    say('A 组小结：byte_eq = %d/%d（全部 r == 1.0）'
        % (sum(1 for r in results['A'] if r[1]), len(results['A'])))

    # ---------------- B ----------------
    say('')
    say('=' * 104)
    say('B 组：**r != 1.0** ⇒ 必须真分岔；并用 numpy 独立复算 `d2 <= r` 的命中集核对 v240')
    say('=' * 104)
    for tag, case in B:
        nm = tag.split()[0]
        cp = os.path.join(work, 'B_%s.txt' % nm)
        REF.dump_case(case, cp)
        o1 = os.path.join(work, 'B_%s_218.txt' % nm)
        o2 = os.path.join(work, 'B_%s_240.txt' % nm)
        rc1, e1 = run_case(exe218, cp, o1)
        rc2, e2 = run_case(exe240, cp, o2)
        a218 = REF.load_out(o1) if rc1 == 0 else None
        a240 = REF.load_out(o2) if rc2 == 0 else None
        diff = int((a218 != a240).sum()) if (a218 is not None and a240 is not None) else -1
        r = float(case.r)
        thr240 = np.float32(r) if r > 0.0 else np.float32(0.0)     # v240: r2 = r
        thr218 = np.float32(r) * np.float32(r)                     # v218: r2 = r*r
        exp240 = expect_out(case, thr240)
        exp218 = expect_out(case, thr218)
        m240 = int((a240 != exp240).sum()) if a240 is not None else -1
        m218 = int((a218 != exp218).sum()) if a218 is not None else -1
        say('')
        say('-' * 104)
        say('%s   n=%d m=%d d=%d k=%d r=%g ign=%d  ptr_x=%s ptr_y=%s'
            % (tag, case.x.shape[0], case.y.shape[0], case.x.shape[1], int(case.k),
               r, int(case.ignore_same),
               np.asarray(case.ptr_x).reshape(-1).tolist(),
               np.asarray(case.ptr_y).reshape(-1).tolist()))
        say('  rc218=%d rc240=%d   **分岔元素 = %d / %d**'
            % (rc1, rc2, diff, 2 * a240.size if a240 is not None else -1))
        say('  命中数：v218(阈值 r*r=%.6g) = %d     v240(阈值 r=%.6g) = %d'
            % (float(thr218), hits_count(a218) if a218 is not None else -1,
               float(thr240), hits_count(a240) if a240 is not None else -1))
        say('  numpy 复算：v218 vs `d2 <= r*r` 差 %d 元素；v240 vs `d2 <= r` 差 %d 元素 %s'
            % (m218, m240, '✅' if m240 == 0 else '❌'))
        say('  全命中槽数（不含 (-1,-1)）：E=%d，v218 填 %d / v240 填 %d'
            % (a240.size // 2 if a240 is not None else -1,
               hits_count(a218) if a218 is not None else -1,
               hits_count(a240) if a240 is not None else -1))
        shown = 0
        for i in range(int(case.y.shape[0])):
            w2 = a218[1, i * int(case.k):(i + 1) * int(case.k)].tolist()
            w4 = a240[1, i * int(case.k):(i + 1) * int(case.k)].tolist()
            if w2 == w4:
                continue
            nh2 = len([v for v in w2 if v != -1])
            nh4 = len([v for v in w4 if v != -1])
            say('    i=%-3d v218 命中 %d 个 / v240 命中 %d 个 / K=%d'
                % (i, nh2, nh4, int(case.k)))
            if shown == 0:
                say('          v218 row1[:8] = %s' % (w2[:8],))
                say('          v240 row1[:8] = %s' % (w4[:8],))
            shown += 1
            if shown >= 2:
                break
        results['B'].append((tag, diff, m240, m218, rc1, rc2))
    say('')
    say('B 组小结：%d/%d 条真分岔（diff > 0）；v240 与 `d2 <= r` 的 numpy 复算 0 差 %d/%d 条'
        % (sum(1 for x in results['B'] if x[1] > 0), len(results['B']),
           sum(1 for x in results['B'] if x[2] == 0), len(results['B'])))

    # ---------------- C ----------------
    say('')
    say('=' * 104)
    say('C 组：退化 ⇒ rc 全 0 / 不越界（424242 哨兵）/ 结构自检（空槽成对、row0=i）')
    say('=' * 104)
    say('%-26s %-9s %-5s %-8s %-7s %-9s %s'
        % ('case', 'rc218/240', 'E', '777残留', 'struct', 'eq218', 'note'))
    for tag, case in C:
        nm = tag.split()[0]
        cp = os.path.join(work, 'C_%s.txt' % nm)
        dump_case_raw(case, cp)
        o1 = os.path.join(work, 'C_%s_218.txt' % nm)
        o2 = os.path.join(work, 'C_%s_240.txt' % nm)
        rc1, e1 = run_case(exe218, cp, o1)
        rc2, e2 = run_case(exe240, cp, o2)
        E = int(case.y.shape[0]) * int(case.k)
        a = REF.load_out(o2) if rc2 == 0 else None
        sok, sreason = (False, 'rc!=0')
        cnt777 = -1
        if a is not None:
            cnt777 = int((a == 777).sum())
            sok, sreason = struct_ok(a, int(case.x.shape[0]), int(case.k))
        eq = None
        if rc1 == 0 and rc2 == 0:
            a1 = REF.load_out(o1)
            eq = bool(a1.shape == a.shape and np.array_equal(a1, a))
        note = ''
        if int(case.k) == 0:
            note = 'k=0 ⇒ E=0'
        elif a is not None:
            note = '非空槽 %d / 空槽 %d' % (hits_count(a), E - hits_count(a))
        if not sok:
            note += '  ❌ ' + sreason
        say('%-26s %d/%d        %-5d %-8d %-7s %-9s %s'
            % (tag, rc1, rc2, E, cnt777, sok, eq, note))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        results['C'].append((tag, rc1, rc2, sok, cnt777, eq))

    # ---------------- 汇总 ----------------
    say('')
    say('=' * 104)
    okA = all(r[1] for r in results['A'])
    okB = all(r[1] > 0 and r[2] == 0 for r in results['B'])
    okC = all(r[1] == 0 and r[2] == 0 and r[3] and r[4] == 0 for r in results['C'])
    say('A 组（r == 1.0 逐字节相同）      : %d/%d  %s'
        % (sum(1 for r in results['A'] if r[1]), len(results['A']), 'PASS' if okA else 'FAIL'))
    say('B 组（r != 1.0 真分岔 + 复算 0 差）: %d/%d  %s'
        % (sum(1 for r in results['B'] if r[1] > 0 and r[2] == 0), len(results['B']),
           'PASS' if okB else 'FAIL'))
    say('C 组（退化 rc=0 + 结构自检）      : %d/%d  %s'
        % (sum(1 for r in results['C'] if r[1] == 0 and r[2] == 0 and r[3] and r[4] == 0),
           len(results['C']), 'PASS' if okC else 'FAIL'))
    say('RESULT: %s' % ('ALL PASS' if (okA and okB and okC) else 'FAIL'))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n(log -> %s)' % os.path.relpath(LOG, ROOT))
    return 0 if (okA and okB and okC) else 1


if __name__ == '__main__':
    sys.exit(main())
