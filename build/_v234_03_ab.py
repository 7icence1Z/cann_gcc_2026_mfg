# -*- coding: utf-8 -*-
"""[v234] A/B/C 三组亲测：真 kernel，跑 ops/radius/v234-localslot 与底座 v218-wrapscan。

复用 build/_v233_ab.py 的 IO 管道（私有 IO 根、私有 build/radius_io.exe），
但**校验规则完全换掉**：v233 问"留哪 K 个"，v234 问"写到哪个槽"。

核心对拍（不依赖任何 localslot 参考实现）：
  ① 跑 v218 真 kernel 得到 out_a（每查询的命中串就在它自己的 [i*K,(i+1)*K) 里）；
  ② 用 3 行放置规则（base = (i - py[b])*K，升序落槽、后写覆盖先写）从 out_a 重建期望 out_x；
  ③ 断言 v234 真 kernel 的 out_b == out_x 逐元素相等。
A 组另加：bx == 1 ⇒ 必须与 v218 **逐字节**相同（构造性，与 by 无关）。
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _v233_ab as H  # noqa: E402  （复用 IO 管道；本文件自己实现全部判定）

ROOT = H.ROOT
REF = H.REF
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K234 = os.path.join(ROOT, 'ops', 'radius', 'v234-localslot', 'op_kernel', 'radius.cpp')
LOG = os.path.join(ROOT, 'build', '_v234_ab.log')
H.IO_ROOT = os.path.join(ROOT, 'build', '_v234_io')   # 与 v233 的私有根分开
H.LOG = LOG

CELL218 = 'wrap-attrlocal-global-scan'
CELL234 = 'wrap-attrlocal-global-scan-localslot'
say = H.say

gen = H.gen
mk_case = H.mk_case
rand_points = H.rand_points


# --------------------------------------------------------------- 放置规则重建
def parts(case):
    px = np.asarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.asarray(case.ptr_y, dtype=np.int64).reshape(-1)
    m = int(np.asarray(case.y).shape[0])
    n = int(np.asarray(case.x).shape[0])
    k = int(case.k)
    if px.size < 1:
        px = np.array([0], dtype=np.int64)
    if py.size < 1:
        py = np.array([0], dtype=np.int64)
    return px, py, m, n, k


def counts_of(out, m, k):
    """v218 输出里每条查询的命中数（它的私有块里 row0 == i 的那一段长度）。"""
    cs = []
    for i in range(m):
        seg = out[0, i * k:(i + 1) * k]
        c = 0
        while c < k and seg[c] == i:
            c += 1
        cs.append(c)
    return cs


def base_of(i, case):
    px, py, m, n, k = parts(case)
    bx = px.size - 1
    by = py.size - 1
    if bx <= 1 or by < 1:
        return i * k
    b = int(np.searchsorted(py, i, side='right')) - 1
    b = min(max(b, 0), by - 1)
    return (i - int(py[b])) * k


def rebuild(case, out218):
    """3 行放置规则：base 用批内号，升序落槽，后写覆盖先写。"""
    px, py, m, n, k = parts(case)
    exp = np.full((2, m * k), -1, dtype=np.int64)
    if k == 0:
        return exp
    cs = counts_of(out218, m, k)
    for i in range(m):
        c = cs[i]
        if c == 0:
            continue
        base = base_of(i, case)
        if base < 0:
            continue
        exp[0, base:base + c] = i
        exp[1, base:base + c] = out218[1, i * k:i * k + c]
    return exp


def struct_ok_local(a, m, n):
    """localslot 版结构自检：不能再用"槽 i*K 属于查询 i"的假设（v233 那个 helper 会误判）。"""
    r0, r1 = a[0], a[1]
    if not np.all((r0 >= -1) & (r0 < m)):
        return (False, 'row0 out of [-1, m)')
    if not np.all((r1 >= -1) & (r1 < n)):
        return (False, 'row1 out of [-1, n)')
    if not np.all((r0 == -1) == (r1 == -1)):
        return (False, '(-1,-1) pairing broken')
    return (True, '')


def region_stats(case, out218):
    """返回 (各批查询数, 覆盖槽数, 被 >=2 条查询覆盖的槽数, 写入次数, v218 非空槽数)。"""
    px, py, m, n, k = parts(case)
    cs = counts_of(out218, m, k)
    cov = np.zeros(max(m * k, 0), dtype=np.int64)
    for i in range(m):
        c = cs[i]
        if c == 0:
            continue
        b0 = base_of(i, case)
        if b0 < 0:
            continue
        cov[b0:b0 + c] += 1
    batches = [int(py[t + 1] - py[t]) for t in range(len(py) - 1)] if py.size > 1 else [m]
    return (batches, int(np.count_nonzero(cov > 0)), int(np.count_nonzero(cov > 1)),
            int(cov.sum()), int(sum(cs)))


# ------------------------------------------------------------------ 用例清单
def main():
    work = os.path.join(H.IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)

    # ---- A：bx == 1（≥8 条）⇒ 与 v218 逐字节相同；其中 4 条 by >= 2 证明
    #      "yb = a.seg ? py[b] : 0" 里的 seg = (bx > 1) 是真的在起作用（不是巧合）
    A = [
        ('A1 bx=1 by=1 r=.15 k=8', gen(2431, 60, 20, 2, 1, 1, 8, 0.15, False)),
        ('A2 bx=1 by=1 r=.09 k=4', gen(2432, 80, 24, 2, 1, 1, 4, 0.09, False)),
        ('A3 bx=1 by=1 d=3 r=.36 k=6', gen(2433, 40, 10, 3, 1, 1, 6, 0.36, False)),
        ('A4 bx=1 by=2 多 y 批 r=.12 k=4', gen(2434, 60, 20, 2, 1, 2, 4, 0.12, False)),
        ('A5 bx=1 by=3 多 y 批 r=2.99 k=8', gen(2435, 7, 40, 2, 1, 3, 8, 2.99, False)),
        ('A6 bx=1 by=4 多 y 批 ign=1 k=5',
         mk_case(rand_points(2436, 50, 2), [0, 50], [0, 13, 26, 39, 50], 0.11, 5, True)),
        ('A7 bx=1 by=1 m>n r=2.99 k=8>=n', gen(2437, 7, 40, 2, 1, 1, 8, 2.99, False)),
        ('A8 bx=1 by=1 x==y r=.11 k=5',
         mk_case(rand_points(2438, 50, 2), [0, 50], [0, 50], 0.11, 5, False)),
        ('A9 bx=1 by=1 n=3 r=2.99 k=4>=n', gen(2439, 3, 5, 2, 1, 1, 4, 2.99, False)),
    ]
    # ---- B：by >= 2 且 bx == by >= 2 ⇒ 各批写入区间必然互相重叠（都从槽 0 起写）
    #      注意 bx < by 不在本组：那会让 kernel 的 a.px[b] 越界读（v218 同样越界），属契约外，
    #      见下面的 OO 小节。
    B = [
        ('B1 bx=2 by=2 稠密 r=1', gen(2441, 60, 20, 2, 2, 2, 4, 1.0, False)),
        ('B2 bx=2 by=2 x==y 稠密 ign=1',
         mk_case(rand_points(2442, 40, 2), [0, 20, 40], [0, 20, 40], 100.0, 4, True)),
        ('B3 bx=2 by=2 ign=1 k=8 半稀疏', gen(2443, 80, 24, 2, 2, 2, 8, 0.55, True)),
        ('B4 bx=5 by=5 n>m k=3', gen(2444, 100, 8, 2, 5, 5, 3, 1.40, False)),
        ('B5 bx=2 by=2 d=3 稠密 ign=1', gen(2445, 50, 18, 3, 2, 2, 4, 100.0, True)),
        ('B6 bx=4 by=4 各批不等长 + 一个空批 ign=1',
         mk_case(rand_points(2446, 64, 2), [0, 8, 24, 40, 64], [0, 4, 12, 16, 16],
                 1.0, 4, True, y=rand_points(2446 + 977, 16, 2))),
        ('B7 bx=3 by=3 半稀疏 k=2 r=0.6', gen(2447, 60, 20, 2, 3, 3, 2, 0.60, False)),
        ('B8 bx=2 by=2 fp16 d=3 r=1', gen(2448, 50, 12, 3, 2, 2, 4, 1.0, False,
                                        dtype='f16')),
    ]
    # ---- C：退化 + 未写槽兜底 + 一个越界契约的对照（不参与判定）
    C = [
        ('C1 k=0 (E=0)', gen(2451, 10, 5, 2, 2, 2, 0, 1.0, False)),
        ('C2 r=0 ⇒ 全 (-1,-1)', gen(2452, 40, 10, 2, 2, 2, 6, 0.0, False)),
        ('C3 bx=0 (ptr_x=[0])',
         mk_case(rand_points(2453, 10, 2), [0], [0, 5], 1.0, 4, False,
                 y=rand_points(2453 + 977, 5, 2))),
        ('C4 by=0 (ptr_y=[0]) bx=2',
         mk_case(rand_points(2454, 10, 2), [0, 5, 10], [0], 1.0, 4, False,
                 y=rand_points(2454 + 977, 5, 2))),
        ('C5 n=0 (m=5,k=4)', mk_case(np.zeros((0, 2), np.float32), [0], [0, 5],
                                     1.0, 4, False, y=rand_points(2455, 5, 2))),
        ('C6 m=0 (n=10,k=4)', mk_case(rand_points(2456, 10, 2), [0, 5, 10], [0],
                                     1.0, 4, False, y=np.zeros((0, 2), np.float32))),
        ('C7 k>n (n=5,m=6,k=32)', gen(2457, 5, 6, 2, 2, 2, 32, 5.0, False)),
        ('C8 k=128 大槽 (bx=1)', gen(2458, 150, 3, 2, 1, 1, 128, 9.0, False)),
        ('C9 bx=0 by=0 双零',
         mk_case(rand_points(2459, 6, 2), [0], [0], 1.0, 3, False,
                 y=rand_points(2459 + 977, 4, 2))),
        ('C10 n=1 m=4 k=1 单点', gen(2460, 1, 4, 2, 1, 1, 1, 9.0, False)),
        ('C11 by=3 bx=3 中间批 0 查询（x=30 点 / y=20 点）',
         mk_case(rand_points(2461, 30, 2), [0, 10, 20, 30], [0, 8, 8, 20], 1.0, 4, False,
                 y=rand_points(2461 + 977, 20, 2))),
        ('C12 bx=4 by=4 小数组 k=2', gen(2462, 3, 5, 2, 4, 4, 2, 2.0, False)),
    ]
    # ---- OO：契约外形状（只报告，不参与判定）
    OO = [
        ('O1 ptr_y[0]=2 > 0（违反 L267/268）',
         mk_case(rand_points(2471, 20, 2), [0, 10, 20], [2, 8, 20], 1.0, 4, False)),
        ('O2 bx=2 by=3（b=2 那批的窗是空的）',
         mk_case(rand_points(2472, 50, 2), [0, 25, 50], [0, 18, 37, 50], 1.0, 4, False)),
    ]

    say('=' * 104)
    say('[v234] A/B/C 三组亲测 —— 真 kernel（私有 IO 根 build/_v234_io/<tag>/）')
    say('=' * 104)
    say('ref  md5=%s   MATRIX=%d 格' % (H.md5(H.REF_PY), len(REF.MATRIX)))
    say('v218 kernel md5=%s  (%d B)' % (H.md5(K218), os.path.getsize(K218)))
    say('v234 kernel md5=%s  (%d B)' % (H.md5(K234), os.path.getsize(K234)))
    say('env  RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal ⇒ a.seg = (a.bx > 1)')
    say('')
    say('本包的不变量：yb = a.seg ? ptr_y[b] : 0 且 a.seg = (bx > 1)')
    say('   ⇒ bx == 1 时 slot = (i - 0)*K = i*K ⇒ 与 v218 **逐位相同（构造性，与 by 无关）**；')
    say('   ⇒ bx >= 2 且 by >= 2 时每批都从槽 0 起写 ⇒ 区间重叠 + 尾部整段没人写，')
    say('      尾部由 RadiusRunRange 开头的 [v234] 预填兜底（否则会留 777 / 判题机预填 0）。')
    say('')

    r218, hs218 = H.private_root('v218')
    first = os.path.join(work, 'boot.txt')
    REF.dump_case(A[0][1], first)
    exe218 = H.build_exe(r218, hs218, K218, first, 'v218')
    r234, hs234 = H.private_root('v234')
    exe234 = H.build_exe(r234, hs234, K234, first, 'v234')
    say('')

    res = {'A': [], 'B': [], 'C': []}

    # ---------------------------------------------------------------- A
    say('=' * 104)
    say('A 组：bx == 1（9 条，其中 4 条 by >= 2）⇒ 必须与 v218 **逐字节相同**')
    say('=' * 104)
    say('%-32s %-3s %-3s %-4s %-8s %-7s %s'
        % ('case', 'bx', 'by', 'k', 'rc218/234', 'byte_eq', 'vs 本包语义格'))
    for tag, case in A:
        nm = tag.split()[0]
        cp = os.path.join(work, 'A_%s.txt' % nm)
        REF.dump_case(case, cp)
        o1 = os.path.join(work, 'A_%s_218.txt' % nm)
        o2 = os.path.join(work, 'A_%s_234.txt' % nm)
        rc1, e1 = H.run_case(exe218, cp, o1)
        rc2, e2 = H.run_case(exe234, cp, o2)
        b1 = open(o1, 'rb').read() if rc1 == 0 else b''
        b2 = open(o2, 'rb').read() if rc2 == 0 else b''
        eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        px, py, m, n, k = parts(case)
        bx, by = px.size - 1, py.size - 1
        m234 = 'n/a'
        if rc2 == 0:
            a234 = REF.load_out(o2)
            if not (by > 1 and bx == 1):
                m234 = int((a234 != REF.golden(case, CELL234)).sum())
            else:
                m234 = 'n/a(格不建模)'
        say('%-32s %-3d %-3d %-4d %d/%d      %-7s %s'
            % (tag, bx, by, k, rc1, rc2, eq, m234))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        res['A'].append((tag, eq, bx, by, m234, rc1, rc2))
    say('')
    say('A 组小结：byte_eq = %d/%d（其中 by >= 2 的 %d 条也全等）'
        % (sum(1 for r in res['A'] if r[1]), len(res['A']),
           sum(1 for r in res['A'] if r[3] >= 2)))

    # ---------------------------------------------------------------- B
    say('')
    say('=' * 104)
    say('B 组：by >= 2 且 bx >= 2 ⇒ 各批写入区间互相重叠，必须**真分岔**；')
    say('      并用 "v218 命中串 + 3 行放置规则" 重建期望值逐元素对拍')
    say('=' * 104)
    for tag, case in B:
        nm = tag.split()[0]
        cp = os.path.join(work, 'B_%s.txt' % nm)
        REF.dump_case(case, cp)
        o1 = os.path.join(work, 'B_%s_218.txt' % nm)
        o2 = os.path.join(work, 'B_%s_234.txt' % nm)
        rc1, e1 = H.run_case(exe218, cp, o1)
        rc2, e2 = H.run_case(exe234, cp, o2)
        a218 = REF.load_out(o1)
        a234 = REF.load_out(o2)
        px, py, m, n, k = parts(case)
        bx, by = px.size - 1, py.size - 1
        diff = int((a218 != a234).sum())
        exp = rebuild(case, a218)
        xdiff = int((exp != a234).sum())
        batches, union, multi, writes, fill218 = region_stats(case, a218)
        cell234 = int((a234 != REF.golden(case, CELL234)).sum())
        cell218 = int((a218 != REF.golden(case, CELL218)).sum())
        say('')
        say('-' * 104)
        say('%s   n=%d m=%d d=%d k=%d r=%g ign=%d  ptr_x=%s ptr_y=%s'
            % (tag, n, m, case.x.shape[1], k, case.r, int(case.ignore_same),
               px.tolist(), py.tolist()))
        say('  各批查询数=%s   覆盖槽=[0,%d) / 总 %d 槽'
            % (batches, max(batches) * k, m * k))
        fill234 = int(np.count_nonzero(a234[0] >= 0))
        say('  写入次数=%d（= v218 非空槽数）  v234 最终非空槽数=%d  '
            '被覆盖写掉的槽=%d  被 >=2 条查询覆盖的槽=%d'
            % (writes, fill234, writes - fill234, multi))
        say('  rc218=%d rc234=%d   **分岔元素 = %d / %d**   重建对拍差 = %d   '
            'v234 vs 本包格 = %d   v218 vs v218 格 = %d'
            % (rc1, rc2, diff, 2 * a218.size, xdiff, cell234, cell218))
        shown = 0
        cs = counts_of(a218, m, k)
        for i in range(m):
            if cs[i] == 0:
                continue
            own = np.nonzero(a234[0] == i)[0]        # 最终归它所有的槽
            if own.size == 0:
                continue
            b0 = int(own.min())
            kept = int(own.size)
            src = a218[1, i * k:i * k + cs[i]]
            dst = a234[1, b0:b0 + kept].tolist()
            say('  i=%-3d 命中 %-3d 个 → 落槽基址 (i-yb)*K = %-4d  最终保留 %-3d 槽 [%d,%d)  '
                '值 %s%s'
                % (i, cs[i], base_of(i, case), kept, b0, b0 + kept,
                   str(dst[:6]) + ('...' if len(dst) > 6 else ''),
                   '  == 该查询命中串的前 %d 个' % kept
                   if dst == src[:kept].tolist() else '  !! 与命中串不符'))
            shown += 1
            if shown >= 3:
                break
        res['B'].append((tag, diff, xdiff, cell234, cell218, rc1, rc2, multi, union))
    say('')
    say('B 组小结：%d 条全部真分岔（diff > 0）；重建对拍 %d/%d 条 0 差；'
        'v234 = 本包格 0 差 %d/%d；v218 = v218 格 0 差 %d/%d'
        % (sum(1 for r in res['B'] if r[1] > 0),
           sum(1 for r in res['B'] if r[2] == 0), len(res['B']),
           sum(1 for r in res['B'] if r[3] == 0), len(res['B']),
           sum(1 for r in res['B'] if r[4] == 0), len(res['B'])))

    # ---------------------------------------------------------------- C
    say('')
    say('=' * 104)
    say('C 组：退化 / 未写槽兜底 / 上限（12 条，必须 rc=0、无 777 残留、结构自检通过）')
    say('=' * 104)
    say('%-34s %-6s %-8s %-9s %-9s %s'
        % ('case', 'rc', 'byte_eq', 'struct', 'no777', 'vs 本包格/v218'))
    for tag, case in C:
        nm = tag.split()[0]
        cp = os.path.join(work, 'C_%s.txt' % nm)
        H.dump_case_raw(case, cp)     # bx=0/by=0/n=0/m=0 也要能写
        o1 = os.path.join(work, 'C_%s_218.txt' % nm)
        o2 = os.path.join(work, 'C_%s_234.txt' % nm)
        rc1, e1 = H.run_case(exe218, cp, o1)
        rc2, e2 = H.run_case(exe234, cp, o2)
        b1 = open(o1, 'rb').read() if rc1 == 0 else b''
        b2 = open(o2, 'rb').read() if rc2 == 0 else b''
        eq = (rc1 == 0 and rc2 == 0 and b1 == b2)
        px, py, m, n, k = parts(case)
        bx, by = px.size - 1, py.size - 1
        ok_struct = ok777 = 'n/a'
        celltxt = ''
        if rc2 == 0:
            a234 = REF.load_out(o2)
            a218_raw = REF.load_out(o1) if rc1 == 0 else None
            ok_struct = struct_ok_local(a234, m, n)
            ok777 = not bool(np.any(a234 == 777))
            modelable = not (by > 1 and bx == 1) and bx != 0 and by != 0 and m > 0 and n > 0
            if modelable:
                d1 = int((a234 != REF.golden(case, CELL234)).sum())
                if a218_raw is not None:
                    d2 = int((a218_raw != REF.golden(case, CELL218)).sum())
                    eq2 = int((a218_raw != a234).sum())
                    celltxt = '本包=%d v218=%d  vs218=%d' % (d1, d2, eq2)
                else:
                    celltxt = '本包=%d v218=n/a' % d1
            else:
                celltxt = '格不建模（bx=%d by=%d）' % (bx, by)
        say('%-34s %-6s %-8s %-9s %-9s %s'
            % (tag, rc2, eq, ok_struct, ok777, celltxt))
        if e1 or e2:
            say('    stderr: %r %r' % (e1, e2))
        res['C'].append((tag, rc2, eq, ok_struct, ok777))
    say('')
    say('C 组小结：rc=0 %d/%d；无 777 残留 %d/%d；结构自检通过 %d/%d'
        % (sum(1 for r in res['C'] if r[1] == 0), len(res['C']),
           sum(1 for r in res['C'] if r[4] is True), len(res['C']),
           sum(1 for r in res['C'] if r[3][0] is True), len(res['C'])))

    # ---------------------------------------------------------------- OO
    say('')
    say('=' * 104)
    say('契约外形状（题面 L267/268 与批配对要求；只报告，不参与判定）')
    say('=' * 104)
    for tag, case in OO:
        cp = os.path.join(work, 'OO_%s.txt' % tag.split()[0])
        H.dump_case_raw(case, cp)
        o1 = os.path.join(work, 'OO_%s_218.txt' % tag.split()[0])
        o2 = os.path.join(work, 'OO_%s_234.txt' % tag.split()[0])
        rc1, _ = H.run_case(exe218, cp, o1)
        rc2, e2 = H.run_case(exe234, cp, o2)
        say('%s  rc218=%d rc234=%d' % (tag, rc1, rc2))
        if rc2 == 0:
            a234 = REF.load_out(o2)
            px, py, m, n, k = parts(case)
            bx, by = int(px.size) - 1, int(py.size) - 1
            neg = [i for i in range(m) if base_of(i, case) < 0]
            # 能否与参考格对拍：只要没有越界读就算。
            #   kernel 用 a.px[b]（b 从 0 走到 by-1）⇒ 仅当 by-1 > bx 时 px 越界。
            #   base < 0 的查询两边都钳到 0（golden 见 [v234] 那段；kernel 见 hunk A）
            #   ⇒ 钳位一致，仍然可比。by > bx 但 by-1 == bx（如 bx2/by3）读的是
            #   ptr_x[Bx] = n 这个端点，完全在界内 ⇒ 也可比。
            can = (by - 1) <= bx
            neq = -1
            why = 'n/a'
            if not can:
                why = 'n/a（by-1 > bx ⇒ a.px[b] 越界读，v218 同样越界）'
            else:
                # 参考格自身对 ptr 端点有校验（ptr_y[-1] 必须 == m）：O1 这种"端点与 m
                # 不符"的畸形输入 golden() 直接拒绝，属于"格不建模"，不是 kernel 差。
                try:
                    neq = int((a234 != REF.golden(case, CELL234)).sum())
                except ValueError as e:
                    why = '格不建模（golden 拒绝该 ptr：%s）' % str(e).split('\n')[0][:96]
                    neq = -1
            say('  base < 0 的查询 %r；kernel 与参考格差 %s'
                % (neg, why if neq < 0 else neq))
            say('  ⚠️ 本包沿用 v218 的读法（a.px[b] / a.py[b] 直接索引）：by-1 > bx 时 px 越界读，'
                'v218 同样越界 ⇒ 不是本包引入的回归')
    say('  （O1 的 golden 与 kernel 都按 a.seg 取 yb：bx == 1 ⇒ yb == 0 ⇒ 即使 ptr_y[0] = 2 > 0，'
        '槽位基址仍是 i*K ⇒ 与 v218 逐位同（这是 bx == 1 那条构造性不变量的又一例）；'
        'O2 的 b = Bx 那批窗为空，v234 不写、v218 写 k 个 (-1,-1) ⇒ 二者必然不同）')

    fail = 0
    checks = [
        (all(r[1] for r in res['A']), 'A 组 9/9 逐字节等于 v218'),
        (sum(1 for r in res['A'] if r[3] >= 2) >= 3, 'A 组含 >=3 条 by>=2 的 bx==1 用例'),
        (all(r[1] > 0 for r in res['B']), 'B 组全部真分岔'),
        (all(r[2] == 0 for r in res['B']), 'B 组重建对拍 0 差'),
        (all(r[3] == 0 for r in res['B']), 'B 组 v234 == 本包语义格'),
        (all(r[4] == 0 for r in res['B']), 'B 组 v218 == v218 语义格'),
        (all(r[7] > 0 for r in res['B']), 'B 组每条都有槽被 >=2 条查询覆盖'),
        (all(r[1] == 0 for r in res['C']), 'C 组 rc=0'),
        (all(r[4] is True for r in res['C']), 'C 组无 777 残留'),
        (all(r[3][0] is True for r in res['C']), 'C 组结构自检通过'),
    ]
    say('')
    say('=' * 104)
    for cond, name in checks:
        say('  %-4s %s' % ('OK' if cond else 'FAIL', name))
        if not cond:
            fail += 1
    say('')
    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))
    import io
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(H.OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read()
    print('\n[log] ' + os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
