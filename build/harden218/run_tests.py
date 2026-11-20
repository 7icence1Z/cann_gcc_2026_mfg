#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""run_tests.py —— v218 健壮性最小复现套件（只写 build/harden218/）。

对拍口径（很关键，先说清楚）：
  * `CELL_OWN`   = `wrap-attrlocal-global-scan`。这是 v218 自己声称的语义格
    （AGENTS.md：「`v218` 逐元素等于 `wrap-attrlocal-global-scan`」），
    所以 "kernel != CELL_OWN" 是**它自家实现层面的 bug**，不需要任何语义辩论。
  * `CELL_STMT`  = `wrap-attr-global-scan`。题面字面口径（L254 主句 + L279：剔除 `j == i`，全局号）。
    用它单独隔离"剔除基准"这一维。
每一条都跑 bn ∈ {1, 3, 7, 40}（并发无关），并做 OOB 读探测
（x 缓冲尾部追加哨兵，两次不同 padval 输出若不同 ⇒ 读到 x 之外）。
"""
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import numpy as np
import radius_ref as R
import h218

KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v218-wrapscan', 'op_kernel', 'radius.cpp')
CELL_OWN = 'wrap-attrlocal-global-scan'
# 矩阵里没有 "wrap + 全局剔除" 这一格（v218 只加了两格 wrap-attrlocal-*），
# 所以用等价 dict 构造"题面字面口径"的对照：window=wrap、excl=global（L279 的 j==i）、jframe=global。
CELL_STMT = dict(window='wrap', excl='global', jframe='global', order='scan', batch='py')

LOG = []

try:                                  # Windows 控制台默认 GBK，会炸在 '⇒' 上
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
except Exception:
    pass


def say(s):
    print(s)
    LOG.append(s)


def mkcase(name, x, y, r, k, px, py, ign=False, dtype='f32'):
    case = R.CASE(x=np.ascontiguousarray(x, dtype=np.float32),
                  y=np.ascontiguousarray(y, dtype=np.float32),
                  r=float(r), k=int(k),
                  ptr_x=np.asarray(px, dtype=np.int64).reshape(-1),
                  ptr_y=np.asarray(py, dtype=np.int64).reshape(-1),
                  ignore_same=bool(ign), dtype=dtype)
    path = os.path.join(HERE, 'cases', name + '.txt')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    R.dump_case(case, path)
    return case, path


def slots_bad(got, want):
    """返回 (差异槽数, 差异元素数)。"""
    bad = got != want
    return int(np.count_nonzero(np.any(bad, axis=0))), int(np.count_nonzero(bad))


def run_case(exe, case, path, tag):
    """跑 bn ∈ {1,3,7,40}，返回 {bn: out数组}；顺带做 OOB 读探测。"""
    E = int(case.y.shape[0]) * int(case.k)
    outs = {}
    crash = []
    for bn in (1, 3, 7, 40):
        op = os.path.join(HERE, 'cases', '%s.bn%d.out.txt' % (tag, bn))
        p = h218.run(exe, path, op, bn=bn)
        if p.returncode != 0 or not os.path.exists(op):
            crash.append((bn, p.returncode, (p.stderr or '')[-300:]))
            continue
        outs[bn] = R.load_out(op)
    # OOB 读探测：只在 bn=1 上做，padval 0 vs 1000
    oob = 'n/a'
    if E > 0 and case.x.shape[0] > 0:
        o1 = os.path.join(HERE, 'cases', '%s.pad0.out.txt' % tag)
        o2 = os.path.join(HERE, 'cases', '%s.pad1.out.txt' % tag)
        p1 = h218.run(exe, path, o1, bn=1, padn=64, padval=0.0)
        p2 = h218.run(exe, path, o2, bn=1, padn=64, padval=1000.0)
        if p1.returncode != 0 or p2.returncode != 0:
            oob = 'pad-run-rc=%d/%d' % (p1.returncode, p2.returncode)
        else:
            a1 = R.load_out(o1)
            a2 = R.load_out(o2)
            oob = 'READ-OOB' if not np.array_equal(a1, a2) else 'clean'
    return outs, crash, oob


def check(tag, case, path, exe, cells):
    outs, crash, oob = run_case(exe, case, path, tag)
    n, d = case.x.shape
    m = case.y.shape[0]
    head = ('%-26s N=%-5d M=%-5d D=%-2d K=%-5d BX=%-2d BY=%-2d r=%-10.4g ign=%d f16=%d'
            % (tag, n, m, d, case.k, case.ptr_x.size - 1, case.ptr_y.size - 1,
               case.r, int(case.ignore_same), int(case.dtype == 'f16')))
    say(head)
    if crash:
        say('   CRASH: %r' % (crash,))
    for cname in cells:
        want = R.golden(case, cname)
        label = cname if isinstance(cname, str) else 'STATEMENT-LITERAL(wrap,excl=global)'
        res = []
        for bn, got in sorted(outs.items()):
            if got.shape != want.shape:
                res.append('bn%d SHAPE %r' % (bn, got.shape))
                continue
            sb, eb = slots_bad(got, want)
            res.append('bn%d %d/%d' % (bn, sb, eb))
        say('   vs %-32s %s' % (label, '  '.join(res)))
    say('   x-past-end read: %s' % oob)
    return outs, crash, oob


def main():
    exe, src = h218.build(KERNEL, tag='h218')
    say('# v218 健壮性最小复现（kernel = %s）' % KERNEL)
    say('# md5 = %s' % __import__('hashlib').md5(open(KERNEL, 'rb').read()).hexdigest())
    say('')

    # ---------------- A. 基线：d=2/3、单批/多批、fp16 —— 应当全 0 差 ----------------
    say('## A. 基线（应 0 差，用来证明 harness 本身没歪）')
    for tag, d, bx, by, ign, f16 in (
            ('A1-d3-single', 3, 1, 1, False, False),
            ('A2-d2-single', 2, 1, 1, False, False),
            ('A3-d3-multi', 3, 3, 3, True, False),
            ('A4-d2-multi', 2, 2, 2, True, False),
            ('A5-d3-f16', 3, 3, 3, True, True),
            ('A6-d2-f16-multi', 2, 4, 4, False, True)):
        c = R.gen_case(7, 40, 13, d=d, bx=bx, by=by, k=6, r=0.8,
                       ignore_same=ign, dtype='f16' if f16 else 'f32')
        p = os.path.join(HERE, 'cases', tag + '.txt')
        os.makedirs(os.path.dirname(p), exist_ok=True)
        R.dump_case(c, p)
        check(tag, c, p, exe, [CELL_OWN])
    say('')

    # ---------------- B. d = 4（题面写 D∈{2,3}，但 d 分派是 if/else） ----------------
    say('## B. d=4：分派是 `d==3 ? DD=3 : DD=2`，d=4 静默走 DD=2')
    for seed, tag in ((11, 'B1-d4-random'), (12, 'B2-d4-random')):
        c = R.gen_case(seed, 40, 13, d=4, bx=2, by=2, k=6, r=0.8)
        p = os.path.join(HERE, 'cases', tag + '.txt')
        R.dump_case(c, p)
        check(tag, c, p, exe, [CELL_OWN])
    # B3: 只在前 2 维相同、第 3/4 维远离 —— DD=2 会把它们全判成命中（d2=0）
    n, m, D = 6, 3, 4
    x = np.zeros((n, D), np.float32); y = np.zeros((m, D), np.float32)
    x[:, 0] = 0.5; x[:, 1] = 0.5
    y[:, 0] = 0.5; y[:, 1] = 0.5
    x[:, 2:] = np.array([[0, 0], [10, 10], [20, 20], [30, 30], [40, 40], [50, 50]], np.float32)
    y[:, 2:] = np.array([[0, 0], [100, 100], [200, 200]], np.float32)
    c, p = mkcase('B3-d4-confined', x, y, 0.5, 8, [0, 3, 6], [0, 1, 3])
    outs, crash, oob = check('B3-d4-confined', c, p, exe, [CELL_OWN])
    if 1 in outs:
        say('   got row1(bn=1) = %s' % outs[1][1].tolist())
        say('   want(CELL_OWN) = %s' % R.golden(c, CELL_OWN)[1].tolist())
    say('')

    # ---------------- C. d = 1（x 是 (N,) 或 (N,1)） ----------------
    say('## C. d=1：host 把 d 取成 1（`GetDimNum()<=1 ⇒ d=1`，op_host/radius.cpp:34），kernel 仍走 DD=2')
    c = R.gen_case(21, 12, 4, d=1, bx=1, by=1, k=6, r=0.8)
    p = os.path.join(HERE, 'cases', 'C1-d1.txt')
    R.dump_case(c, p)
    check('C1-d1', c, p, exe, [CELL_OWN])
    c = R.gen_case(22, 40, 13, d=1, bx=2, by=2, k=6, r=0.8, ignore_same=True)
    p = os.path.join(HERE, 'cases', 'C2-d1-multi.txt')
    R.dump_case(c, p)
    check('C2-d1-multi', c, p, exe, [CELL_OWN])
    say('')

    # ---------------- D. r 极小：r*r 在 fp32 下溢为 0 ----------------
    say('## D. r 极小：host 只存 r2（op_host/radius.cpp:68），kernel 门控是 `r2 > 0`（radius.cpp:125）')
    for r in (1e-25, 1e-30, 1e-22, 1e-20):
        n, m, D = 5, 2, 3
        x = np.array([[0, 0, 0], [1, 0, 0], [2, 2, 0], [3, 3, 3], [4, 4, 4]], np.float32)
        y = np.array([[0, 0, 0], [9, 9, 9]], np.float32)   # y[0] 与 x[0] **完全重合**
        tag = 'D-r%.0e' % r
        c, p = mkcase(tag, x, y, r, 4, [0, 5], [0, 2])
        outs, crash, oob = check(tag, c, p, exe, [CELL_OWN])
        r2 = float(np.float32(np.float32(r) * np.float32(r)))
        say('   float32(r) = %r  ⇒ r2 = %r  (r2>0 ? %s)' % (r, r2, r2 > 0.0))
        if 1 in outs:
            say('   got  row1 = %s' % outs[1][1].tolist())
            say('   want row1 = %s' % R.golden(c, CELL_OWN)[1].tolist())
    say('')

    # ---------------- E. ignore_same_index + 环绕第二段（剔除失效） ----------------
    say('## E. ignore_same：剔除式 `(j-xb)==(i-yb)`（radius.cpp:142/150/158/166/177）')
    say('   pass 1 里 j < xb ⇒ 左式恒 < 0，右式 `i-yb >= 0` ⇒ **第二段永不剔除**')
    n, m, D = 10, 6, 2
    x = np.array([[i, 0] for i in range(10)], np.float32)          # x[i] = (i,0)
    y = np.array([[i + 2, 0] for i in range(6)], np.float32)       # y[i] = (i+2,0)
    px = [0, 6, 10]      # bx=2
    py = [0, 2, 6]       # by=2  ⇒ px[1]=6 > py[1]=2
    c, p = mkcase('E1-ign-wrap', x, y, 2.0, 4, px, py, ign=True)
    outs, crash, oob = check('E1-ign-wrap', c, p, exe, [CELL_OWN, CELL_STMT])
    if 1 in outs:
        got = outs[1]
        selfpair = [(int(got[0, s]), int(got[1, s])) for s in range(got.shape[1])
                    if got[0, s] >= 0 and got[0, s] == got[1, s]]
        say('   got 里 (row0==row1) 的自配对槽: %s' % selfpair)
        say('   got  row1 = %s' % got[1].tolist())
        say('   want row1 (CELL_OWN) = %s' % R.golden(c, CELL_OWN)[1].tolist())
        say('   want row1 (CELL_STMT)= %s' % R.golden(c, CELL_STMT)[1].tolist())
    say('')

    # ---------------- F. bx != by（本地 519 条一条都没有） ----------------
    say('## F. bx != by：`bx < by` 时 b>=bx 的查询整段 (-1,-1)（radius.cpp:232-238）')
    for tag, bxx, byy in (('F1-bx2-by3', 2, 3), ('F2-bx3-by2', 3, 2), ('F3-bx1-by3', 1, 3)):
        c = R.gen_case(31, 45, 18, d=3, bx=bxx, by=byy, k=6, r=1.2, ignore_same=True)
        p = os.path.join(HERE, 'cases', tag + '.txt')
        R.dump_case(c, p)
        outs, crash, oob = check(tag, c, p, exe, [CELL_OWN])
        if 1 in outs:
            got = outs[1]
            empty_q = int(np.count_nonzero(got[0, 0::int(c.k)] < 0))
            say('   bn=1 全空查询数 = %d / %d' % (empty_q, int(c.y.shape[0])))
        say('   ref beyond=empty 口径下 CELL_OWN 自身也是同样的空段 ⇒ 见报告 §2 的"语义未定"标注')
    say('')

    # ---------------- G. 退化输入 ----------------
    say('## G. 退化：N=0 / M=0 / K=0 / r=0 / r=1e30 / 空批')
    for tag, kw, r, k in (
            ('G1-N0', dict(n=0, m=5, d=3, bx=1, by=1), 1.0, 4),
            ('G2-M0', dict(n=5, m=0, d=3, bx=1, by=1), 1.0, 4),
            ('G3-K0', dict(n=5, m=3, d=3, bx=1, by=1), 1.0, 0),
            ('G4-r0', dict(n=20, m=5, d=3, bx=2, by=2), 0.0, 4),
            ('G5-r1e30', dict(n=20, m=5, d=3, bx=2, by=2), 1e30, 4),
            ('G6-emptyx', dict(n=20, m=6, d=3, bx=3, by=3, empty_x=1), 1.0, 4),
            ('G7-emptyy', dict(n=20, m=6, d=3, bx=3, by=3, empty_y=1), 1.0, 4)):
        c = R.gen_case(41, r=r, k=k, **kw)
        p = os.path.join(HERE, 'cases', tag + '.txt')
        R.dump_case(c, p)
        outs, crash, oob = check(tag, c, p, exe, [CELL_OWN] if c.y.shape[0] > 0 and c.k > 0 else [])
    say('')

    # ---------------- H. K 边界 ----------------
    say('## H. K 边界：K=1 / 127 / 128 / 129 / 4096（v218 无定长栈数组）')
    for k in (1, 127, 128, 129, 4096):
        c = R.gen_case(51, 60, 8, d=3, bx=2, by=2, k=k, r=1.5, ignore_same=True)
        tag = 'H1-K%d' % k
        p = os.path.join(HERE, 'cases', tag + '.txt')
        R.dump_case(c, p)
        check(tag, c, p, exe, [CELL_OWN])
    say('')

    txt = '\n'.join(LOG) + '\n'
    dst = os.path.join(HERE, 'TESTLOG.md')
    with io.open(dst, 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('\nwrote', dst)


if __name__ == '__main__':
    main()
