# -*- coding: utf-8 -*-
"""[v230] A / B / C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

"与 cell_diff 相同的 IO 通路"：把 tools/radius_hostsim.py **逐字节**复制到私有根目录
build/_v230_io/<tag>/tools/radius_hostsim.py。hostsim 的 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe。
驱动方式也与 cell_diff 一致：先 `--kernel ... --io-case c0 --io-out ... --io-bn 1 --keep`
编一次，再对每个用例直接跑 exe（case, out, bn=1）。env 照抄 build/_v222_ab.py：
RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal（编译期烘进 exe）。

A：ignoreSame = 0（含 bx=by=1 / bx=3 / k>n / r=0 / n≠m / m>n / x==y 自配对 / px==py) 
   ⇒ v230 与 v218 **逐字节相同**（构造性安全点）。
   另加 A8/A9：ptr_x == ptr_y 且 ignSame=1 / bx=1,by>1 且 ignSame=1 —— 两式此时也恒等。
B：ignSame = 1 且 ptr_x != ptr_y ⇒ 必须**真分岔**；
   逐查询给 b / xb / yb / v218 剔掉的 j（= i - py[b] + px[b]）/ 本包剔掉的 j（= i），
   并给出 x==y 与 x!=y 两种输入下 d2 == 0 自配对的成立性。
C：退化（k=0 / r=0 / bx=0 / by=0 / n≠m / n>m / m>n / i 超 ptr_x[bx] / by>bx / bx>by）
   ⇒ 不崩、不越界（hostsim 的 32 字节 424242 哨兵 rc 检查）。

比对基准：tools/radius_ref.py（只读）：
  v218 应当逐元素 = 'wrap-attrlocal-global-scan'
  v230 应当逐元素 = 「门控全局」格（MATRIX 里缺，用等价 cell dict 直接算）
产出：stdout + build/_v230_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v230_io')
LOG = os.path.join(ROOT, 'build', '_v230_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K230 = os.path.join(ROOT, 'ops', 'radius', 'v230-wrapexcl', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        h.update(fh.read())
    return h.hexdigest().upper()


def load_ref():
    spec = importlib.util.spec_from_file_location('radius_ref', REF_PY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REF = load_ref()
# 本包真正实现的格子：门控全局剔除（excl='attr' ⇒ ignore_same 真才剔 j == i）。
# lead 于本轮把它作为新格加进了 MATRIX（65 → 66），优先按名字取；取不到就自己构造等价 dict。
CELL_NAME = 'wrap-attr-global-scan'
CELL_GATED_GLOBAL = CELL_NAME
try:
    assert any(c['name'] == CELL_NAME for c in REF.MATRIX)
except Exception:
    CELL_NAME = '<自建 dict>'
    CELL_GATED_GLOBAL = dict(window='wrap', excl='attr', jframe='global', order='scan',
                             beyond='empty', batch='py', start='px', fill=REF.FILL)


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
    say('[build] %-5s exe = %s   md5(kernel)=%s' %
        (tag, os.path.relpath(exe, ROOT), md5(kernel)))
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')[-800:]


# ------------------------------------------------------------------ 用例构造
def case_from_x(x, ptr_x, ptr_y, r, k, ign, y=None, dtype='f32'):
    x = np.ascontiguousarray(x, dtype=np.float32)
    y = x.copy() if y is None else np.ascontiguousarray(y, dtype=np.float32)
    return REF.CASE(x=x, y=y, r=float(r), k=int(k),
                    ptr_x=np.asarray(ptr_x, dtype=np.int64),
                    ptr_y=np.asarray(ptr_y, dtype=np.int64),
                    ignore_same=bool(ign), dtype=dtype)


def rand_points(seed, cnt, d, lo=0.0, hi=1.0):
    rng = np.random.default_rng(int(seed))
    return (rng.random((int(cnt), int(d))) * (hi - lo) + lo).astype(np.float32)


def mk_pair(seed, n, m, d, px, py, r, k, ign, same=False, dtype='f32'):
    x = rand_points(seed, n, d)
    if same:
        assert n == m
        return case_from_x(x, px, py, r, k, ign, y=x.copy(), dtype=dtype)
    y = rand_points(seed + 977, m, d)
    return case_from_x(x, px, py, r, k, ign, y=y, dtype=dtype)


def gen_plan(seed, n, m, d, bx, by, k, r, ign, dtype='f32'):
    return REF.gen_case(seed=seed, n=n, m=m, d=d, bx=bx, by=by, k=k, r=r,
                        ignore_same=ign, dtype=dtype)


def d2_f32(x, j, y, i):
    """与 kernel 同序的 float32 累加。"""
    acc = np.float32(0.0)
    for dd in range(x.shape[1]):
        t = np.float32(x[j, dd]) - np.float32(y[i, dd])
        acc = np.float32(acc + np.float32(t * t))
    return float(acc)


def dump_case_raw(case, path):
    """手写 7 行用例文件：允许 BX = 0 / BY = 0（ref 的 dump_case 会拒），
    其余格式与 radius_ref.dump_case 逐字一致（C 端 IO_MAIN 也不校验 BX>=1）。"""
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, d = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    lines = [
        '%d %d %d %d %d f32' % (n, m, d, int(case.k), 1 if case.ignore_same else 0),
        float(case.r).hex(),
        '%d %d' % (px.size - 1, py.size - 1),
        ' '.join(str(int(v)) for v in px),
        ' '.join(str(int(v)) for v in py),
        x.astype('<f4').tobytes().hex(),
        y.astype('<f4').tobytes().hex(),
    ]
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def struct_ok(a, n, k):
    """结构自检：空槽必须成对 (-1,-1)；非空槽 row0 == i = slot // k、row1 ∈ [0, n)。"""
    if a.shape[0] != 2:
        return False
    e = a.shape[1]
    if e != 0 and k > 0 and e % k != 0:
        return False
    for s in range(e):
        r0 = int(a[0, s])
        r1 = int(a[1, s])
        if r0 == -1:
            if r1 != -1:
                return False
            continue
        if r0 != s // k:
            return False
        if not (0 <= r1 < n):
            return False
    return True


# ------------------------------------------------------------------ 主流程
def main():
    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    # ---- A 组
    A = [
        ('A1 bx=by=1 ign=0', gen_plan(2301, 60, 20, 2, 1, 1, 8, 1.0, False)),
        ('A2 bx=3 ign=0 n!=m', gen_plan(2302, 80, 24, 2, 3, 3, 4, 1.0, False)),
        ('A3 k>n ign=0', gen_plan(2303, 12, 6, 2, 2, 2, 32, 5.0, False)),
        ('A4 r=0 ign=0', gen_plan(2304, 40, 10, 2, 2, 2, 6, 0.0, False)),
        ('A5 n>m ign=0', gen_plan(2305, 100, 8, 2, 5, 5, 3, 1.2, False)),
        ('A6 m>n ign=0', gen_plan(2306, 10, 30, 2, 2, 3, 4, 1.0, False)),
        ('A7 x==y 自配对 ign=0', mk_pair(2307, 40, 40, 2, [0, 10, 25, 40],
                                         [0, 20, 30, 40], 100.0, 4, False, same=True)),
        ('A8 px==py ign=1', mk_pair(2308, 40, 40, 2, [0, 10, 25, 40],
                                    [0, 10, 25, 40], 1.0, 4, True, same=True)),
        ('A9 bx=1,by=3 ign=1', gen_plan(2309, 40, 30, 2, 1, 3, 4, 1.0, True)),
    ]
    # ---- B 组：ignSame=1 且 ptr_x != ptr_y
    B = [
        ('B1 x==y dense r=100', mk_pair(2311, 40, 40, 2, [0, 10, 25, 40],
                                        [0, 20, 30, 40], 100.0, 4, True, same=True)),
        ('B2 x==y dense r=100 (反向偏置)', mk_pair(2312, 40, 40, 2, [0, 20, 30, 40],
                                                   [0, 10, 25, 40], 100.0, 3, True, same=True)),
        ('B3 x!=y dense r=100', mk_pair(2313, 80, 24, 2, [0, 27, 53, 80],
                                        [0, 8, 16, 24], 100.0, 4, True)),
        ('B4 x!=y 稀疏 r=0.6', mk_pair(2314, 60, 20, 2, [0, 20, 40, 60],
                                       [0, 7, 14, 20], 0.6, 8, True)),
        ('B5 x==y 稀疏 r=0.3', mk_pair(2315, 25, 25, 2, [0, 5, 15, 25],
                                       [0, 12, 18, 25], 0.3, 2, True, same=True)),
        ('B6 x!=y d=3 r=0.7', mk_pair(2316, 50, 18, 3, [0, 15, 50],
                                      [0, 6, 18], 0.7, 4, True)),
    ]
    # ---- C 组：退化
    C = [
        ('C1 k=0', gen_plan(2321, 10, 5, 2, 1, 1, 0, 1.0, False)),
        ('C2 r=0', gen_plan(2322, 40, 10, 2, 2, 2, 6, 0.0, False)),
        ('C3 bx=0 (ptr_x=[0])', case_from_x(rand_points(2323, 10, 2), [0], [0, 5], 1.0, 4, False,
                                           y=rand_points(2323 + 977, 5, 2))),
        ('C4 by=0 (ptr_y=[0])', case_from_x(rand_points(2324, 10, 2), [0, 5, 10], [0], 1.0, 4, False,
                                           y=rand_points(2324 + 977, 5, 2))),
        ('C5 n!=m (10/20) bx=2 by=2', case_from_x(rand_points(2325, 10, 2), [0, 5, 10],
                                                 [0, 10, 20], 1.0, 4, False,
                                                 y=rand_points(2325 + 977, 20, 2))),
        ('C6 n>m (100/7)', case_from_x(rand_points(2326, 100, 2), [0, 50, 100],
                                       [0, 3, 7], 1.0, 4, False,
                                       y=rand_points(2326 + 977, 7, 2))),
        ('C7 m>n (7/100)', case_from_x(rand_points(2327, 7, 2), [0, 3, 7],
                                       [0, 30, 60, 100], 1.0, 4, False,
                                       y=rand_points(2327 + 977, 100, 2))),
        ('C8 i 超 ptr_x[bx] (n=10,m=30,bx=2,by=3)',
         case_from_x(rand_points(2328, 10, 2), [0, 5, 10], [0, 10, 20, 30], 1.0, 4, True,
                     y=rand_points(2328 + 977, 30, 2))),
        ('C9 by>bx (bx=2,by=3) ign=1', gen_plan(2329, 50, 18, 2, 2, 3, 4, 1.0, True)),
        ('C10 bx>by (bx=3,by=2) ign=1', gen_plan(2330, 50, 18, 2, 3, 2, 4, 1.0, True)),
    ]

    say('=' * 100)
    say('[v230] A/B/C 三组亲测 —— 真 kernel（私有 IO 根，不碰共享 build/radius_io.exe）')
    say('=' * 100)
    say('ref  md5=%s' % md5(REF_PY))
    say('v218 md5=%s   v230 md5=%s' % (md5(K218), md5(K230)))
    say('env  RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal')
    say('')

    # 私有 exe
    r218, hs218 = private_root('v218')
    first = os.path.join(work, 'boot.txt')
    REF.dump_case(A[0][1], first)
    exe218 = build_exe(r218, hs218, K218, first, 'v218')
    r230, hs230 = private_root('v230')
    exe230 = build_exe(r230, hs230, K230, first, 'v230')
    say('')

    results = {'A': [], 'B': [], 'C': []}

    # ---------------- A
    say('=' * 100)
    say('A 组：ignoreSame = 0 ⇒ 必须与 v218 **逐字节相同**（构造性安全点）')
    say('=' * 100)
    say('%-34s %-8s %-10s %-10s %-8s %s'
        % ('case', 'k', 'rc218/230', 'bytes_eq', 'arr_eq', 'm230 vs 门控全局格'))
    for tag, case in A:
        cp = os.path.join(work, 'A_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'A_%s_218.txt' % tag.split()[0])
        o230 = os.path.join(work, 'A_%s_230.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe230, cp, o230)
        b1 = open(o218, 'rb').read() if rc1 == 0 else b''
        b2 = open(o230, 'rb').read() if rc2 == 0 else b''
        byte_eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        a218 = REF.load_out(o218) if rc1 == 0 else None
        a230 = REF.load_out(o230) if rc2 == 0 else None
        arr_eq = a218 is not None and a230 is not None and a218.shape == a230.shape \
            and bool(np.array_equal(a218, a230))
        # wrap 格用 ptr_y 映射批号并做 `b >= bx ⇒ 全空`，它**不建模** kernel 的
        # seg=(bx>1) 门控 ⇒ bx==1 且 by>1 的 shape 仪器不覆盖（本地 519 条 bx==by 519/519）。
        bx = int(np.asarray(case.ptr_x).size) - 1
        by = int(np.asarray(case.ptr_y).size) - 1
        modelable = not (bx == 1 and by > 1)
        mg = 'n/a'
        if modelable and rc2 == 0:
            mg = int((a230 != REF.golden(case, CELL_GATED_GLOBAL)).sum())
        say('%-34s %-8d %d/%d       %-10s %-8s %s'
            % (tag, int(case.k), rc1, rc2, byte_eq, arr_eq, mg))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        results['A'].append((tag, byte_eq, arr_eq, -1 if mg == 'n/a' else mg, modelable))
    say('')
    say('A 组小结：byte_eq=%d/%d' % (sum(1 for r in results['A'] if r[1]), len(results['A'])))
    say('（A9 的 ref 列 n/a：`bx==1 且 by>1` 的 shape 没有任何 wrap 格能建模——它们把批号')
    say('  一律按 ptr_y 映射并做 `b >= bx ⇒ 全空`，而 kernel 在 seg=(bx>1)=false 时走全量扫。）')

    # ---------------- B
    say('')
    say('=' * 100)
    say('B 组：ignSame = 1 且 ptr_x != ptr_y ⇒ 必须**真分岔**')
    say('=' * 100)
    for tag, case in B:
        cp = os.path.join(work, 'B_%s.txt' % tag.split()[0])
        REF.dump_case(case, cp)
        o218 = os.path.join(work, 'B_%s_218.txt' % tag.split()[0])
        o230 = os.path.join(work, 'B_%s_230.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe230, cp, o230)
        a218 = REF.load_out(o218)
        a230 = REF.load_out(o230)
        diff = int((a218 != a230).sum())
        mg = int((a230 != REF.golden(case, CELL_GATED_GLOBAL)).sum())
        m218 = int((a218 != REF.golden(case, CELL218)).sum())
        same_xy = bool(np.array_equal(case.x, case.y))
        x = case.x
        y = case.y
        n = int(x.shape[0])
        px = np.asarray(case.ptr_x, dtype=np.int64)
        py = np.asarray(case.ptr_y, dtype=np.int64)
        bx = px.size - 1
        by = py.size - 1
        k = int(case.k)
        r2 = float(np.float32(case.r) * np.float32(case.r))
        say('')
        say('-' * 100)
        say('%s   n=%d m=%d d=%d k=%d r=%g ign=%d  x==y: %s  ptr_x=%s ptr_y=%s'
            % (tag, n, int(y.shape[0]), x.shape[1], k, case.r,
               int(case.ignore_same), same_xy, px.tolist(), py.tolist()))
        say('  rc218=%d rc230=%d   分岔元素 = %d    v230 vs 门控全局格 = %d    v218 vs attrlocal 格 = %d'
            % (rc1, rc2, diff, mg, m218))
        say('  %-4s %-3s %-4s %-4s %-6s %-6s %-8s %-8s %s'
            % ('i', 'b', 'xb', 'yb', 'j218', 'j230', 'hit218', 'hit230', 'row1: v218 | v230'))
        shown = 0
        for i in range(int(y.shape[0])):
            b = 0
            while (b + 1) < by and py[b + 1] <= i:
                b += 1
            if b >= bx:
                continue
            xb, yb = int(px[b]), int(py[b])
            j218 = i - yb + xb
            j230 = i
            hit218 = (0 <= j218 < n) and (d2_f32(x, j218, y, i) <= r2)
            hit230 = (0 <= j230 < n) and (d2_f32(x, j230, y, i) <= r2)
            g = a218[1, i * k:(i + 1) * k].tolist()
            w = a230[1, i * k:(i + 1) * k].tolist()
            if g == w:
                continue
            say('  %-4d %-3d %-4d %-4d %-6d %-6d %-8s %-8s %s | %s'
                % (i, b, xb, yb, j218, j230,
                   '%s(d2=%.3g)' % (hit218, d2_f32(x, j218, y, i)),
                   '%s(d2=%.3g)' % (hit230, d2_f32(x, j230, y, i)), g, w))
            shown += 1
            if shown >= 8:
                say('  ...（只列前 8 个分岔查询）')
                break
        say('  d2==0 自配对：x==y ⇒ j == i 处必然 d2 = 0（%s）；'
            'x!=y ⇒ 一般不可能（j==i 比较的是两个不同点）' % ('本例成立' if same_xy else '本例不适用'))
        results['B'].append((tag, diff, mg, m218))

    # ---------------- C
    say('')
    say('=' * 100)
    say('C 组：退化 ⇒ 不崩 / 不越界（32 B 424242 哨兵，rc != 0 即越界写）')
    say('=' * 100)
    say('%-40s %-10s %-12s %-10s %-10s %-8s %s'
        % ('case', 'rc218/230', 'out_size', 'eq218', 'm230', 'struct', 'note'))
    for tag, case in C:
        cp = os.path.join(work, 'C_%s.txt' % tag.split()[0])
        px = np.asarray(case.ptr_x).reshape(-1)
        py = np.asarray(case.ptr_y).reshape(-1)
        modelable = (px.size >= 2 and py.size >= 2)
        if modelable:
            REF.dump_case(case, cp)
        else:
            dump_case_raw(case, cp)      # bx=0 / by=0：ref 的 dump/load 都不接受
        o218 = os.path.join(work, 'C_%s_218.txt' % tag.split()[0])
        o230 = os.path.join(work, 'C_%s_230.txt' % tag.split()[0])
        rc1, e1 = run_case(exe218, cp, o218)
        rc2, e2 = run_case(exe230, cp, o230)
        sz = os.path.getsize(o230) if (rc2 == 0 and os.path.exists(o230)) else -1
        eq = None
        mg = -1
        sok = False
        if rc1 == 0 and rc2 == 0:
            a218 = REF.load_out(o218)
            a230 = REF.load_out(o230)
            eq = bool(a218.shape == a230.shape and np.array_equal(a218, a230))
            sok = struct_ok(a230, int(case.x.shape[0]), int(case.k))
            if modelable:
                want = REF.golden(case, CELL_GATED_GLOBAL)
                mg = -1 if a230.shape != want.shape else int((a230 != want).sum())
        note = ''
        if not modelable:
            note = 'bx/by=0，ref 不可表达（dump/load 均要求 >=1）'
        if e1 or e2:
            note += ' stderr %r %r' % (e1, e2)
        say('%-40s %d/%d       %-12d %-10s %-10s %-8s %s'
            % (tag, rc1, rc2, sz, eq, mg, sok, note))
        results['C'].append((tag, rc1, rc2, eq, mg, sok, modelable))

    # ---------------- 汇总
    say('')
    say('=' * 100)
    say('汇总')
    say('=' * 100)
    a_ok = all(r[1] and r[2] for r in results['A'])
    b_ok = all(r[1] > 0 for r in results['B'])
    b_ref = all(r[2] == 0 for r in results['B'])
    c_ok = all(r[1] == 0 and r[2] == 0 for r in results['C'])
    c_ref = all((r[4] == 0) for r in results['C'] if r[6])
    c_struct = all(r[5] for r in results['C'])
    a_ref = all((r[3] == 0) for r in results['A'] if r[4])
    say('A 全部 byte_eq & arr_eq         : %s' % a_ok)
    say('A 每组都 = 门控全局格(0 差)      : %s（A9 不可建模，已排除）' % a_ref)
    say('B 每条都真分岔 (diff > 0)        : %s' % b_ok)
    say('B v230 都 = 门控全局格(0 差)     : %s' % b_ref)
    say('C 全部 rc=0（哨兵未被踩）        : %s' % c_ok)
    say('C 都能与门控全局格对上(0 差)     : %s（bx/by=0 两条除外）' % c_ref)
    say('C 结构自检(row0==i, row1∈[-1,n)) : %s' % c_struct)
    fail = 0
    for cond, name in ((a_ok, 'A byte-identical'), (a_ref, 'A ref'),
                       (b_ok, 'B diverge'), (b_ref, 'B ref'),
                       (c_ok, 'C no-crash'), (c_ref, 'C ref'),
                       (c_struct, 'C struct')):
        if not cond:
            fail += 1
            say('  !! 未通过：%s' % name)
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    data = open(LOG, 'rb').read()
    assert b'\r' not in data
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
