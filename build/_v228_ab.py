# -*- coding: utf-8 -*-
"""[v228-ycand] 本地亲测（真 kernel 核心，私有 BUILD 目录）：

    A 组：x == y（n == m、逐点相同、ptr_x == ptr_y）⇒ v228 与 v218 **逐字节相同**；
          且两边各自逐元素等于 radius_ref.py 的 'wrap-attrlocal-global-scan' 格
          （= v218 的语义格）⇒ 这是 v228 对"同一点集"用例的构造性安全证明。
    B 组：x != y（n != m / ptr_x != ptr_y / 两团不同点云）⇒ 必须真分岔（same=False），
          且 v228 逐元素等于**本脚本自写的 y-cand 独立参考**（不依赖 radius_ref.py 的格，
          因为 ref 里没有这一格），v218 仍等于它的老格。

    私有 IO 通路：把 tools/radius_hostsim.py 逐字节复制到
    build/_v228_io/<tag>/tools/radius_hostsim.py，hostsim 的 ROOT=dirname(dirname(__file__))
    ⇒ BUILD=build/_v228_io/<tag>/build，每个 kernel 有自己的 radius_io.exe，
    **不碰共享的 build/radius_io.exe**（并发纪律）。

    产出：stdout + build/_v228_04_ab.log（LF-only）。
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
IO_ROOT = os.path.join(ROOT, 'build', '_v228_io')
LOG = os.path.join(ROOT, 'build', '_v228_04_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
REF_PY = os.path.join(ROOT, 'tools', 'radius_ref.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K228 = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'op_kernel', 'radius.cpp')
CELL218 = 'wrap-attrlocal-global-scan'
FILL = -1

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


def private_hostsim(tag):
    root = os.path.join(IO_ROOT, tag)
    tdir = os.path.join(root, 'tools')
    os.makedirs(tdir, exist_ok=True)
    dst = os.path.join(tdir, 'radius_hostsim.py')
    shutil.copyfile(HOSTSIM, dst)
    assert md5(dst) == md5(HOSTSIM), 'hostsim 私有副本与 tools/ 版本不一致'
    return root, dst


def env_ok():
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
    say('[build] %-5s exe = %s   md5(kernel)=%s'
        % (tag, os.path.relpath(exe, ROOT), md5(kernel)))
    return exe


def run_case(exe, case_path, out_path, bn):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, str(bn)], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0 or not os.path.exists(out_path):
        say('!! IO 失败 rc=%d case=%s' % (p.returncode, case_path))
        say((p.stderr or '')[-1200:])
        raise SystemExit(2)
    return p


# --------------------------------------------------------------------------
# v228 的独立 numpy 参考（ref 矩阵里没有这一格，自己写；逐行照 kernel 的结构）
# --------------------------------------------------------------------------
def ref_ycand(case):
    x = np.ascontiguousarray(case.x, dtype=np.float32)
    y = np.ascontiguousarray(case.y, dtype=np.float32)
    n, dim = int(x.shape[0]), int(x.shape[1])
    m = int(y.shape[0])
    k = int(case.k)
    px = np.ascontiguousarray(case.ptr_x, dtype=np.int64).reshape(-1)
    py = np.ascontiguousarray(case.ptr_y, dtype=np.int64).reshape(-1)
    out = np.full((2, m * k), FILL, dtype=np.int64)
    if out.shape[1] == 0 or m == 0:
        return out
    bx, by = int(px.size) - 1, int(py.size) - 1
    seg = bx > 1
    r32 = np.float32(case.r)
    if not (float(r32) > 0.0):
        return out
    r2 = np.float32(r32 * r32)
    for i in range(m):
        b = int(np.searchsorted(py, i, side='right')) - 1
        b = min(max(b, 0), by - 1) if by > 0 else 0
        if seg and b >= bx:
            continue                     # 批号越界 ⇒ 整段空（kernel 里 xe = 0）
        xb = int(px[b]) if seg else 0     # 起点仍来自 ptr_x[b] 的原值
        yb = int(py[b]) if seg else 0     # 剔除基准的批偏移，照抄 v218
        s = (xb % m) if m > 0 else 0
        seq = np.concatenate((np.arange(s, m, dtype=np.int64),
                              np.arange(0, s, dtype=np.int64)))
        xs = y[seq]
        d2 = np.zeros(seq.size, dtype=np.float32)
        yi = y[i]
        for dd in range(dim):
            t = xs[:, dd] - yi[dd]
            d2 += t * t
        hit = seq[np.flatnonzero(d2 <= r2)]
        if case.ignore_same:
            hit = hit[(hit - xb) != (i - yb)]
        hit = hit[:k]
        base = i * k
        out[0, base:base + hit.size] = i
        out[1, base:base + hit.size] = hit
    return out


def wrap_seq(xb, end):
    return np.concatenate((np.arange(xb, end, dtype=np.int64),
                           np.arange(0, xb, dtype=np.int64)))


def main():
    ref = load_ref()
    case_dir = os.path.join(IO_ROOT, 'cases')
    os.makedirs(case_dir, exist_ok=True)
    root218, hs218 = private_hostsim('v218')
    root228, hs228 = private_hostsim('v228')
    say('== v228-ycand 本地亲测（真 kernel 核心，私有 BUILD）==')
    say('hostsim = radius_hostsim.py  md5=%s' % md5(HOSTSIM))
    say('ref     = radius_ref.py  md5=%s（只读；本脚本只用它的 CASE/gen_case/dump_case/'
        'load_case/load_out 与 wrap 老格，不依赖它的字节 md5）' % md5(REF_PY))
    say('v218 kernel md5 = %s  %d B' % (md5(K218), os.path.getsize(K218)))
    say('v228 kernel md5 = %s  %d B' % (md5(K228), os.path.getsize(K228)))
    say('env: RADIUS_SEG=%s RADIUS_BXMODE=%s RADIUS_POLICY=%s（照抄 build/_v222_ab.py）'
        % (env_ok()['RADIUS_SEG'], env_ok()['RADIUS_BXMODE'], env_ok()['RADIUS_POLICY']))
    say('')

    # ---------------- 用例表 ----------------
    # A: same_points=True ⇒ y = x、ptr_y = ptr_x（gen_case 自带，n==m 且 by==bx）
    A_SPEC = [
        ('A1_same_bx1', dict(seed=101, n=60, m=60, d=2, bx=1, k=8, r=1.0)),
        ('A2_same_bx3', dict(seed=102, n=60, m=60, d=3, bx=3, k=4, r=1.0, ignore_same=True)),
        ('A3_same_KgtN', dict(seed=103, n=12, m=12, d=2, bx=1, k=32, r=5.0)),
        ('A4_same_r0', dict(seed=104, n=40, m=40, d=2, bx=2, k=6, r=0.0)),
        ('A5_same_sparse', dict(seed=105, n=80, m=80, d=2, bx=4, k=16, r=0.15, ignore_same=True)),
        ('A6_same_f16', dict(seed=106, n=64, m=64, d=3, bx=2, k=4, r=1.0, dtype='f16')),
        ('A7_same_emptyB', dict(seed=107, n=50, m=50, d=2, bx=5, k=8, r=1.0, empty_x=2)),
        ('A8_same_k1', dict(seed=108, n=30, m=30, d=2, bx=1, k=1, r=2.0)),
        # A9: 尾批全空 —— x 的 40 个点全在批 0，批 1 空 ⇒ ptr_x[1] = 40 = n = m；
        # 查询批仍按 ptr_y = [0, 20, 40] 分成两段 ⇒ i >= 20 的 b = 1。
        ('A9_same_tailEmpty', dict(seed=109, n=40, m=40, d=2, bx=2, k=6, r=1.0)),
    ]
    B_SPEC = [
        ('B1_xy_bx3', dict(seed=201, n=80, m=24, d=2, bx=3, by=3, k=4, r=1.0)),
        ('B2_xy_bx2_ign', dict(seed=202, n=60, m=40, d=3, bx=2, by=2, k=8, r=1.0, ignore_same=True)),
        ('B3_xy_bx4_k2', dict(seed=203, n=50, m=18, d=2, bx=4, by=4, k=2, r=1.5)),
        ('B4_xy_KgtM', dict(seed=204, n=100, m=8, d=2, bx=5, by=5, k=32, r=1.2)),
    ]

    cases = {}
    for tag, kw in A_SPEC:
        if tag == 'A6_same_f16':
            # ref.gen_case(same_points=True, dtype='f16') 有个小坑：y = x.copy() 发生在
            # 量化**之前**，于是 y 不会被量化、x != y（本包不改 ref）。这里手工把两边
            # 都量化成 f16 可表示值再构造 CASE，保证 same_points 的语义真的成立。
            c0 = ref.gen_case(seed=106, n=64, m=64, d=3, bx=2, k=4, r=1.0)
            xq = ref._quantize_f16(c0.x)
            c = ref.CASE(x=xq, y=xq.copy(), r=c0.r, k=c0.k,
                         ptr_x=c0.ptr_x.copy(), ptr_y=c0.ptr_x.copy(),
                         ignore_same=False, dtype='f16')
        elif tag == 'A9_same_tailEmpty':
            # 尾批全空：ptr_x = [0, 40, 40]（批 1 没有 x 点、起点正好 = n = m），
            # ptr_y = [0, 20, 40]（查询仍分两批，i >= 20 落在 b = 1）。
            # x == y 逐点相同（不可见性的前提），只是**批划分不同** —— 这一格就是
            # §1.1 第 3 行：v218 扫 [n,n)+[0,n)，v228 扫 [0, m)（40 % 40 == 0）。
            c0 = ref.gen_case(seed=109, n=40, m=40, d=2, bx=2, k=6, r=1.0)
            c = ref.CASE(x=c0.x, y=c0.x.copy(), r=c0.r, k=c0.k,
                         ptr_x=np.array([0, 40, 40], dtype=np.int64),
                         ptr_y=np.array([0, 20, 40], dtype=np.int64),
                         ignore_same=False, dtype='f32')
        else:
            c = ref.gen_case(same_points=True, **kw)
        assert c.x.shape[0] == c.y.shape[0]
        assert np.array_equal(c.x, c.y), tag
        if tag != 'A9_same_tailEmpty':
            assert np.array_equal(c.ptr_x, c.ptr_y), tag
        cases[tag] = c
    for tag, kw in B_SPEC:
        c = ref.gen_case(**kw)
        assert not np.array_equal(c.x, c.y), tag
        assert c.x.shape[0] != c.y.shape[0] or not np.array_equal(c.ptr_x, c.ptr_y)
        cases[tag] = c
    for tag, c in cases.items():
        ref.dump_case(c, os.path.join(case_dir, tag + '.case.txt'))

    exe218 = build_exe(root218, hs218, K218,
                       os.path.join(case_dir, A_SPEC[0][0] + '.case.txt'), 'v218')
    exe228 = build_exe(root228, hs228, K228,
                       os.path.join(case_dir, A_SPEC[0][0] + '.case.txt'), 'v228')
    say('私有 exe：%s / %s' % (os.path.relpath(exe218, ROOT), os.path.relpath(exe228, ROOT)))
    say('（共享 build/radius_io.exe 未被本脚本读写）')
    say('')

    fail = 0

    # ---------------- A 组 ----------------
    say('---- A：x == y（n == m、逐点相同、ptr_x == ptr_y）⇒ v228 必须与 v218 逐字节相同 ----')
    say('%-16s %3s %3s %2s %3s %4s %4s %6s | same(bytes) | vs218格  vs228=y格' %
        ('case', 'bx', 'by', 'D', 'k', 'n', 'm', 'r'))
    nA_ok = 0
    for tag, kw in A_SPEC:
        c = cases[tag]
        cp = os.path.join(case_dir, tag + '.case.txt')
        o218 = os.path.join(case_dir, 'o_%s_218.txt' % tag)
        o228 = os.path.join(case_dir, 'o_%s_228.txt' % tag)
        run_case(exe218, cp, o218, 1)
        run_case(exe228, cp, o228, 1)
        b218 = open(o218, 'rb').read()
        b228 = open(o228, 'rb').read()
        same = (b218 == b228)
        g218 = ref.load_out(o218)
        g228 = ref.load_out(o228)
        want = ref.golden(c, CELL218)
        e218 = int(np.count_nonzero(g218 != want))
        e228 = int(np.count_nonzero(g228 != want))
        ok = same and e218 == 0 and e228 == 0
        nA_ok += 1 if ok else 0
        if not ok:
            fail += 1
        say('%-16s %3d %3d %2d %3d %4d %4d %6g | %-5s | %-7s %s' %
            (tag, c.ptr_x.size - 1, c.ptr_y.size - 1, c.x.shape[1], c.k,
             c.x.shape[0], c.y.shape[0], c.r,
             'True' if same else 'FALSE', 'eq(%d)' % e218, 'eq(%d)' % e228))
        if not same:
            d = np.flatnonzero(g218.ravel() != g228.ravel())
            say('    !! 第一处不同: flat=%d  v218=%s  v228=%s'
                % (int(d[0]) if d.size else -1,
                   g218.ravel()[d[0]] if d.size else None,
                   g228.ravel()[d[0]] if d.size else None))
    say('[A] 逐字节相同 %d/%d；且两边各自 = 老格 %s（0 差）' % (nA_ok, len(A_SPEC), CELL218))
    say('')

    # ---------------- B 组 ----------------
    say('---- B：x != y ⇒ 必须真分岔；v228 = 自写 y-cand 参考，v218 = 老格 ----')
    say('%-16s %3s %3s %2s %3s %4s %4s %6s %5s | same | v218错 v228vs老格 v228vsY格'
        % ('case', 'bx', 'by', 'D', 'k', 'n', 'm', 'r', 'ign'))
    nB_ok = 0
    for tag, kw in B_SPEC:
        c = cases[tag]
        cp = os.path.join(case_dir, tag + '.case.txt')
        o218 = os.path.join(case_dir, 'o_%s_218.txt' % tag)
        o228 = os.path.join(case_dir, 'o_%s_228.txt' % tag)
        run_case(exe218, cp, o218, 1)
        run_case(exe228, cp, o228, 1)
        same = open(o218, 'rb').read() == open(o228, 'rb').read()
        g218 = ref.load_out(o218)
        g228 = ref.load_out(o228)
        want218 = ref.golden(c, CELL218)
        wantY = ref_ycand(c)
        e_218 = int(np.count_nonzero(g218 != want218))
        e_228_old = int(np.count_nonzero(g228 != want218))
        e_228_y = int(np.count_nonzero(g228 != wantY))
        ok = (not same) and e_218 == 0 and e_228_y == 0
        nB_ok += 1 if ok else 0
        if not ok:
            fail += 1
        say('%-16s %3d %3d %2d %3d %4d %4d %6g %5s | %-5s | %-6d %-9d %-8d' %
            (tag, c.ptr_x.size - 1, c.ptr_y.size - 1, c.x.shape[1], c.k,
             c.x.shape[0], c.y.shape[0], c.r, int(c.ignore_same),
             'True' if same else 'False', e_218, e_228_old, e_228_y))
        # 头几个不同槽位 + 两边的候选来源
        d = np.flatnonzero(g218.ravel() != g228.ravel())
        k = c.k
        shown = 0
        seen_q = []
        for flat in d:
            row = int(flat) // max(1, g218.shape[1])
            slot = int(flat) % max(1, g218.shape[1])
            q = slot // k
            if q in seen_q:
                continue
            seen_q.append(q)
            i = q
            b = int(np.searchsorted(c.ptr_y, i, side='right')) - 1
            b = min(max(b, 0), int(c.ptr_y.size) - 2)
            xb = int(c.ptr_x[b])
            m = int(c.y.shape[0])
            xs = wrap_seq(xb, int(c.x.shape[0]))
            ys = wrap_seq(xb % m, m)
            say('    q=%-3d b=%d px[b]=%-4d py[b]=%-3d  v218: 候选=x[%s...] 池=n=%d  '
                'v228: 候选=y[%s...] 池=m=%d 起点=%d%%%d=%d'
                % (i, b, xb, int(c.ptr_y[b]),
                   ','.join(str(int(t)) for t in xs[:6]), int(c.x.shape[0]),
                   ','.join(str(int(t)) for t in ys[:6]), m, xb, m, xb % m))
            say('          槽 %d: v218=(%d,%d) v228=(%d,%d)'
                % (slot, int(g218[0, slot]), int(g218[1, slot]),
                   int(g228[0, slot]), int(g228[1, slot])))
            shown += 1
            if shown >= 3:
                break
    say('[B] 真分岔且 v228 = y-cand 参考 %d/%d（v218 仍 = 老格）'
        % (nB_ok, len(B_SPEC)))
    say('')

    say('RESULT: %s' % ('ALL PASS' if fail == 0 else 'FAIL (%d 项)' % fail))
    text = '\n'.join(OUT) + '\n'
    assert '\r' not in text
    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    print('\n[log] %s' % os.path.relpath(LOG, ROOT))
    return 0 if fail == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
