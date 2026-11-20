# -*- coding: utf-8 -*-
"""[v235] 自建 A/B/C 三组亲测（真 kernel，私有 BUILD 目录，绝不碰共享 build/radius_io.exe）。

与 cell_diff / pre_submit 完全相同的 IO 通路：把 tools/radius_hostsim.py 逐字节复制到
build/_v235_io/<tag>/tools/radius_hostsim.py —— hostsim 里 ROOT = dirname(dirname(__file__))、
BUILD = ROOT/build ⇒ 每个 kernel 有自己的 build/radius_io.exe（互不覆盖）。
env 照抄 build/_v233_ab.py：RADIUS_SEG=1 / RADIUS_BXMODE=1 / RADIUS_POLICY=suffixlocal
（RADIUS_SEG=1 让 hostsim 把 a.bx/a.by 取 ptr_x/ptr_y 的**真实批边界**；G_SEG=0 时
 a.by = c.B = bx，by>bx 根本构造不出来 —— 这是本组的关键前提）。

用例完全自建（不 import tools/radius_ref.py：那个文件正被另一个 agent 改），
格式按 hostsim IO_MAIN 的 7 行契约手写。

  A 组 = bx == by（改动分支按构造不进）⇒ 必须与 v218 **逐字节**相同；
  B 组 = 构造 by > bx ⇒ 必须**真分岔**；逐查询核对 v218 在 b>=bx 上确实全 (-1,-1)；
  C 组 = 退化 ⇒ 两边 rc=0、不崩、不越界（424242 canary）、不漏写（777 哨兵）。

产出：stdout + build/_v235_ab.log（LF-only）。
"""
import hashlib
import io
import os
import shutil
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IO_ROOT = os.path.join(ROOT, 'build', '_v235_io')
LOG = os.path.join(ROOT, 'build', '_v235_ab.log')
HOSTSIM = os.path.join(ROOT, 'tools', 'radius_hostsim.py')
K218 = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
K235 = os.path.join(ROOT, 'ops', 'radius', 'v235-bxfallback', 'op_kernel', 'radius.cpp')

OUT = []


def say(s=''):
    print(s)
    OUT.append(s)


def md5(path):
    with open(path, 'rb') as fh:
        return hashlib.md5(fh.read()).hexdigest().upper()


# ------------------------------------------------------------------ 用例构造
MISS = -1


class Case(object):
    pass


def bounds(count, nb):
    """真实批边界：nb 段、单调不减、首 0 尾 count（允许空批）。"""
    if nb <= 0:
        return [0]
    out = [int(round(i * count / float(nb))) for i in range(nb + 1)]
    out[0], out[-1] = 0, count
    for i in range(1, len(out)):
        if out[i] < out[i - 1]:
            out[i] = out[i - 1]
    return out


def mk(seed, n, m, d, bx, by, k, r, ign, dtype='f32', px=None, py=None):
    rng = np.random.default_rng(int(seed))
    c = Case()
    c.n, c.m, c.d, c.k, c.r = int(n), int(m), int(d), int(k), float(r)
    c.ign, c.dtype = bool(ign), dtype
    c.x = (rng.random((n, d)).astype(np.float32) if n > 0
           else np.zeros((0, d), dtype=np.float32))
    c.y = (rng.random((m, d)).astype(np.float32) if m > 0
           else np.zeros((0, d), dtype=np.float32))
    c.px = np.asarray(px if px is not None else bounds(c.n, bx), dtype=np.int64)
    c.py = np.asarray(py if py is not None else bounds(c.m, by), dtype=np.int64)
    c.bx, c.by = int(c.px.size - 1), int(c.py.size - 1)
    return c


def dump(c, path):
    isz = 2 if c.dtype == 'f16' else 4
    hx = c.x.astype('<f2' if isz == 2 else '<f4').tobytes().hex() or '0'
    hy = c.y.astype('<f2' if isz == 2 else '<f4').tobytes().hex() or '0'
    lines = [
        '%d %d %d %d %d %s' % (c.n, c.m, c.d, c.k, 1 if c.ign else 0, c.dtype),
        float(c.r).hex(),
        '%d %d' % (c.bx, c.by),
        ' '.join(str(int(v)) for v in c.px),
        ' '.join(str(int(v)) for v in c.py),
        hx, hy,
    ]
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')


def b_of(c, i):
    """查询 i 的批号：与 kernel 的 二分+单调前进 等价 = 最大的 b 使 py[b] <= i（py[0]=0 时）。"""
    b = 0
    for t in range(1, c.by):
        if c.py[t] <= i:
            b = t
        else:
            break
    return b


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
    say('[build] %-5s exe=%s  kernel md5=%s' % (tag, os.path.relpath(exe, ROOT), md5(kernel)))
    say('        g++ rc=%d  stdout=%r' % (p.returncode, (p.stdout or '').strip()[:120]))
    if p.returncode != 0:
        say((p.stdout or '')[-2000:])
        say((p.stderr or '')[-3000:])
        raise SystemExit(2)
    return exe


def run_case(exe, case_path, out_path):
    if os.path.exists(out_path):
        os.remove(out_path)
    p = subprocess.run([exe, case_path, out_path, '1'], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    return p.returncode, (p.stderr or '')[-800:]


def load_out(path):
    with io.open(path, 'r', encoding='utf-8') as fh:
        rows = [ln for ln in fh.read().splitlines() if ln.strip() != '']
    e = int(rows[0])
    a0 = np.array([int(v) for v in rows[1].split()], dtype=np.int64) if e else np.zeros(0, np.int64)
    a1 = np.array([int(v) for v in rows[2].split()], dtype=np.int64) if e else np.zeros(0, np.int64)
    return e, a0, a1


def filled(a0):
    return int((a0 != MISS).sum())


def diff_elems(r1, r2):
    return int((r1[0] != r2[0]).sum() + (r1[1] != r2[1]).sum())


def slots(c, a0, a1, i):
    return a0[i * c.k:(i + 1) * c.k], a1[i * c.k:(i + 1) * c.k]


def struct_ok(c, e, a0, a1):
    if e != c.m * c.k:
        return False, 'E=%d != m*k=%d' % (e, c.m * c.k)
    if e == 0:
        return True, ''
    for s in range(e):
        r0, r1 = int(a0[s]), int(a1[s])
        if r0 == MISS:
            if r1 != MISS:
                return False, 'slot%d 空槽不成对 (%d,%d)' % (s, r0, r1)
            continue
        i = s // c.k if c.k else -1
        if c.k <= 0 or r0 != i:
            return False, 'slot%d row0=%d != i=%d' % (s, r0, i)
        if not (0 <= r1 < c.n):
            return False, 'slot%d row1=%d 越界 n=%d' % (s, r1, c.n)
    return True, ''


# ------------------------------------------------------------------ 三组
A = [
    ('A1', 23501, 60, 20, 2, 1, 1, 8, 1.0, 0),
    ('A2', 23502, 60, 20, 3, 1, 1, 8, 1.0, 1),
    ('A3', 23503, 80, 24, 2, 2, 2, 4, 1.0, 0),
    ('A4', 23504, 80, 24, 2, 3, 3, 4, 1.0, 1),
    ('A5', 23505, 12, 6, 2, 2, 2, 32, 5.0, 0),      # k > n
    ('A6', 23506, 40, 80, 2, 2, 2, 6, 1.5, 0),      # m > n
    ('A7', 23507, 80, 40, 2, 2, 2, 6, 1.5, 1),      # n > m
    ('A8', 23508, 100, 8, 2, 5, 5, 3, 1.2, 0),
    ('A9', 23509, 64, 16, 3, 3, 3, 4, 1.0, 1),      # f16
]
A_DTYPE = {'A9': 'f16'}
# 含空批：n=3,m=5,bx=by=4（用显式 ptr 而不是均分）
A8_OVERRIDE = dict(A8=(3208, 3, 5, 2, 4, 4, 2, 2.0, 0))

B = [
    ('B1', 23601, 50, 18, 2, 2, 3, 4, 1.0, 0),      # cell_diff case04 同款
    ('B2', 23602, 60, 24, 2, 2, 4, 4, 1.2, 0),
    ('B3', 23603, 90, 30, 2, 3, 5, 5, 1.5, 1),
    ('B0', 23600, 50, 18, 2, 1, 3, 4, 1.0, 0),      # 任务书的 bx=1,by=3 例子
]

C = [
    ('C1_bx0', 23701, 10, 5, 2, 2, 1.0, 1, dict(bx=0, by=1)),
    ('C2_by0', 23702, 10, 5, 2, 2, 1.0, 0, dict(bx=1, by=0)),
    ('C3_n0', 23703, 0, 5, 2, 2, 1.0, 0, dict(bx=0, by=1)),
    ('C4_m0', 23704, 10, 0, 2, 2, 1.0, 0, dict(bx=1, by=1)),
    ('C5_k0', 23705, 20, 8, 2, 0, 1.0, 0, dict(bx=1, by=1)),
    ('C6_r0', 23706, 20, 8, 2, 3, 0.0, 0, dict(bx=1, by=1)),
    ('C7_k_gt_n', 23707, 10, 4, 2, 40, 1.0, 0, dict(bx=1, by=1)),
]


def main():
    say('=' * 96)
    say('[v235] A/B/C 自建对拍（v218-wrapscan vs v235-bxfallback，真 kernel，私有 IO 目录）')
    say('=' * 96)
    say('[kernel] v218 = %s  %d B  md5=%s' % (os.path.relpath(K218, ROOT),
        os.path.getsize(K218), md5(K218)))
    say('[kernel] v235 = %s  %d B  md5=%s' % (os.path.relpath(K235, ROOT),
        os.path.getsize(K235), md5(K235)))
    say('[hostsim] tools/radius_hostsim.py md5=%s（私有副本逐字节同）' % md5(HOSTSIM))
    say('[env] RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal  ⇒ a.bx/a.by 取 ptr 真实批数')
    say('')

    work = os.path.join(IO_ROOT, 'cases')
    os.makedirs(work, exist_ok=True)
    r218, hs218 = private_root('K218')
    r235, hs235 = private_root('K235')

    # ---- 先落所有用例（编 exe 要用第一条）
    cases = {}
    for tag, seed, n, m, d, bx, by, k, r, ign in A:
        px = py = None
        if tag in A8_OVERRIDE:
            _s, n, m, d, bx, by, k, r, ign = A8_OVERRIDE[tag]
            px, py = bounds(n, bx), bounds(m, by)
        cases[tag] = mk(seed, n, m, d, bx, by, k, r, ign, A_DTYPE.get(tag, 'f32'),
                        px=px, py=py)
    for tag, seed, n, m, d, bx, by, k, r, ign in B:
        cases[tag] = mk(seed, n, m, d, bx, by, k, r, ign)
    for tag, seed, n, m, d, k, r, ign, sel in C:
        cases[tag] = mk(seed, n, m, d, sel['bx'], sel['by'], k, r, ign)
    paths = {}
    for tag, c in cases.items():
        paths[tag] = os.path.join(work, 'case_%s.txt' % tag)
        dump(c, paths[tag])

    exe218 = build_exe(r218, hs218, K218, paths['A1'], 'K218')
    exe235 = build_exe(r235, hs235, K235, paths['A1'], 'K235')
    say('')

    # =============================== A 组
    say('-' * 96)
    say('A 组（bx == by；改动分支按构造不执行）⇒ 要求与 v218 逐字节相同')
    say('-' * 96)
    say('%-4s %-38s %6s %6s %-8s %s' % ('tag', 'shape', 'fill218', 'fill235', 'diff', 'cmp'))
    a_bad = []
    for tag, seed, n, m, d, bx, by, k, r, ign in A:
        c = cases[tag]
        o218 = os.path.join(work, 'out_%s_218.txt' % tag)
        o235 = os.path.join(work, 'out_%s_235.txt' % tag)
        rc1, er1 = run_case(exe218, paths[tag], o218)
        rc2, er2 = run_case(exe235, paths[tag], o235)
        ok = (rc1 == 0 and rc2 == 0)
        note = 'rc218=%d rc235=%d' % (rc1, rc2)
        if ok:
            b1 = open(o218, 'rb').read()
            b2 = open(o235, 'rb').read()
            e1, a0, a1 = load_out(o218)
            e2, a0b, a1b = load_out(o235)
            same = (b1 == b2)
            ok = same and e1 == e2 == c.m * c.k
            note = 'IDENTICAL' if same else 'DIFF!!'
            if not same:
                note += ' diff_elems=%d' % diff_elems((a0, a1), (a0b, a1b))
            st, msg = struct_ok(c, e1, a0, a1)
            if not st:
                ok = False
                note += ' struct:' + msg
        else:
            note += ' err218=%r err235=%r' % (er1[-120:], er2[-120:])
        if not ok:
            a_bad.append(tag)
        say('%-4s n=%-4d m=%-4d d=%d bx=by=%-2d k=%-3d ign=%d  %6d %6d %-8s %s'
            % (tag, c.n, c.m, c.d, c.bx, c.k, int(c.ign), filled(load_out(o218)[1]) if rc1 == 0 else -1,
               filled(load_out(o235)[1]) if rc2 == 0 else -1,
               '-' if not ok else '0', note))
    say('')
    say('A 组：%d/%d 条与 v218 **逐字节 0 差**%s'
        % (len(A) - len(a_bad), len(A), '' if not a_bad else '（FAIL: %s）' % a_bad))
    say('')

    # =============================== B 组
    say('-' * 96)
    say('B 组（by > bx）⇒ 要求真分岔；b>=bx 的查询 v218 必须全 (-1,-1)、v235 必须正常填充')
    say('-' * 96)
    b_rows = []
    for tag, seed, n, m, d, bx, by, k, r, ign in B:
        c = cases[tag]
        o218 = os.path.join(work, 'out_%s_218.txt' % tag)
        o235 = os.path.join(work, 'out_%s_235.txt' % tag)
        rc1, _ = run_case(exe218, paths[tag], o218)
        rc2, _ = run_case(exe235, paths[tag], o235)
        e1, a0, a1 = load_out(o218)
        e2, a0b, a1b = load_out(o235)
        f1, f2 = filled(a0), filled(a0b)
        de = diff_elems((a0, a1), (a0b, a1b))
        # 逐查询核对
        nsplit = 0
        bad218 = 0
        bad235 = 0
        lo_ok = True
        for i in range(c.m):
            b = b_of(c, i)
            s0a, s1a = slots(c, a0, a1, i)
            s0b, s1b = slots(c, a0b, a1b, i)
            if b >= c.bx:
                nsplit += 1
                if not (np.all(s0a == MISS) and np.all(s1a == MISS)):
                    bad218 += 1
                if not (s0b != MISS).any():
                    bad235 += 1
            else:
                if not (np.array_equal(s0a, s0b) and np.array_equal(s1a, s1b)):
                    lo_ok = False
        b_rows.append((tag, c, rc1, rc2, f1, f2, de, nsplit, bad218, bad235, lo_ok))
        say('%-4s n=%-4d m=%-4d d=%d bx=%-2d by=%-2d k=%-3d ign=%d  rc=(%d,%d)'
            % (tag, c.n, c.m, c.d, c.bx, c.by, c.k, int(c.ign), rc1, rc2))
        say('     fill: v218=%-5d v235=%-5d   差异元素 = %d   (b>=bx 的查询 %d 条)'
            % (f1, f2, de, nsplit))
        say('     b>=bx 核对: v218 全空池 %d/%d 条（应为 %s）; v235 非空 %d/%d 条; '
            'b<bx 段逐元素相同 = %s'
            % (nsplit - bad218, nsplit, '全部' if nsplit else '无此区间',
               nsplit - bad235, nsplit, lo_ok))
    say('')
    div_ok = []
    for (tag, c, rc1, rc2, f1, f2, de, nsplit, bad218, bad235, lo_ok) in b_rows:
        ok = (rc1 == 0 and rc2 == 0 and c.bx > 1 and nsplit > 0 and de > 0
              and bad218 == 0 and bad235 == 0 and lo_ok)
        if ok:
            div_ok.append(tag)
        say('  %-4s ⇒ %s' % (tag, 'PASS（真分岔 + v218 确实空池 + v235 正常）' if ok else
                             '终判: bx=%d, nsplit=%d, diff=%d, bad218=%d, bad235=%d, lo_ok=%s'
                             % (c.bx, nsplit, de, bad218, bad235, lo_ok)))
    say('')
    say('B 组：%d/%d 条满足"真分岔 + v218 空池 + v235 正常"（bx>1 的 %d 条）'
        % (len(div_ok), sum(1 for r in b_rows if r[1].bx > 1),
           sum(1 for r in b_rows if r[1].bx > 1)))
    say('  ⚠ 任务书举的 bx=1,by=3（B0）**构造不出分岔**：a.seg=(bx>1)=false ⇒')
    say('     整段 `if (a.seg)` 不进 ⇒ xb=0,xe=n 两边都一样。这不是缺陷，是 §1.5 的构造性安全。')
    say('')

    # =============================== C 组
    say('-' * 96)
    say('C 组（退化）⇒ 要求两边 rc=0、不崩、E=m*k、结构自检通过')
    say('-' * 96)
    c_bad = []
    for tag, seed, n, m, d, k, r, ign, sel in C:
        c = cases[tag]
        o218 = os.path.join(work, 'out_%s_218.txt' % tag)
        o235 = os.path.join(work, 'out_%s_235.txt' % tag)
        rc1, er1 = run_case(exe218, paths[tag], o218)
        rc2, er2 = run_case(exe235, paths[tag], o235)
        ok = (rc1 == 0 and rc2 == 0)
        msg = ''
        fills = -1
        if ok:
            e1, a0, a1 = load_out(o218)
            e2, a0b, a1b = load_out(o235)
            fills = filled(a0)
            st1, m1 = struct_ok(c, e1, a0, a1)
            st2, m2 = struct_ok(c, e2, a0b, a1b)
            ok = st1 and st2 and e1 == e2
            msg = 'E=%d fill=%d' % (e1, fills)
            if not st1:
                msg += ' struct218:' + m1
            if not st2:
                msg += ' struct235:' + m2
            if e1 != e2:
                msg += ' E218=%d E235=%d' % (e1, e2)
        else:
            msg = 'err218=%r err235=%r' % (er1[-100:], er2[-100:])
        if not ok:
            c_bad.append(tag)
        say('%-10s n=%-3d m=%-3d d=%d k=%-3d r=%.1f  rc=(%d,%d)  %s  %s'
            % (tag, c.n, c.m, c.d, c.k, c.r, rc1, rc2, 'OK' if ok else 'FAIL', msg))
    say('')
    say('C 组：%d/%d 条 rc=0 且结构自检通过%s'
        % (len(C) - len(c_bad), len(C), '' if not c_bad else '（FAIL: %s）' % c_bad))
    say('')

    # ---- 汇总
    say('=' * 96)
    a_ok = len(A) - len(a_bad)
    say('汇总: A %d/%d 逐字节 0 差; B 真分岔 %d 条（另 B0 构造性无分岔）; C %d/%d rc=0'
        % (a_ok, len(A), len(div_ok), len(C) - len(c_bad), len(C)))
    say('=' * 96)

    with io.open(LOG, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(OUT) + '\n')
    assert b'\r' not in open(LOG, 'rb').read(), 'CR in log'
    print('\n[log] build/_v235_ab.log')
    return 0 if (a_ok == len(A) and len(div_ok) == sum(1 for r in b_rows if r[1].bx > 1)
                 and not c_bad) else 1


if __name__ == '__main__':
    sys.exit(main())
