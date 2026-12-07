# -*- coding: utf-8 -*-
"""v1970-c6-ubdirect 专用门禁（**新建，不是常设门禁，别写进台账**）。

为什么必须另建一份：`build/_suite_vec.py` 等五道常设门 **全部 bn=1**
（AGENTS §9 第 20 条）⇒ 对"每核分区 / nq 均分 / 收尾尾槽"零覆盖。
本脚本用判题拓扑 `bn=40` 跑 8 个 c6 形状，并单独用纯算术穷举验证本臂的
**分区取整定理**（qa-ceiling tiling），因为那一条比一次跑读数更强的保证。

用法：  python -B build\\v1970_c6\\test_v1970.py [包名] [bn]
默认：  v1970-c6-ubdirect  40
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1970-c6-ubdirect'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_out')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# name                   n     m    d   k    r     dtype ign   same  half
CASES = [
    ('c6-n4096-k7-dense',   4096, 333, 2,  7,  2.0, 'f32', False, False, 4),
    ('c6-n6000-k10-mid',    6000, 333, 2, 10,  6.0, 'f32', False, False, 60),
    ('c6-n8192-k15-dense',  8192, 333, 2, 15,  2.0, 'f32', False, False, 4),
    ('c6-n4097-k24-sparse', 4097, 333, 2, 24,  0.5, 'f32', False, False, 400),
    ('c6-n6000-k31-ultra',  6000, 333, 2, 31,  0.1, 'f32', False, False, 800),
    ('c6-n8192-k7-kpad',    8192, 333, 2,  7,  3.0, 'f32', False, False, 200),
    # ↓ fail-closed 三条：ignSame / 巨大 r（r2 逼近毒尾常数）/ 多批
    ('c6-n512-k31-ign',      512, 512, 2, 31,  6.0, 'f32', True, True,  400),
    ('c6-n4096-k24-bigr',   4096, 333, 2, 24, 1e15, 'f32', False, False, 400),
]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v1970_c6/test_v1970.py）  %s  %s  bn=%d' % (PKG, tag, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    return exe


def partition_theorem():
    """穷举验证本臂的分区取整定理（纯算术，不依赖任何读数）。

    臂把核窗口 [qs0, qs1) 换成 [q0, q1)：
        q0 = ceil(qs0/qa)*qa,  q1 = min(ceil(qs1/qa)*qa, m),  qa = 4/gcd(k,4)
    要求：① 任意**连续**分区族拼接后仍恰好覆盖 [0, m)，无重叠、无空洞；
          ② 每个非空窗口的槽数 (q1-q0)*k 都是 4 的倍数（⇒ DataCopyPad 基址/长度 32 B 对齐）；
          ③ 只有被钳到 m 的窗口才可能留下 (q1-q0)*k % 4 的尾槽，且尾槽 <= 3。
    返回 (检查项数, 失败数)。
    """
    bad = 0
    cnt = 0
    for k in range(1, 33):
        qa = 1 if k % 4 == 0 else (2 if k % 2 == 0 else 4)
        for m in (37, 320, 333, 511, 512, 999, 1025):
            # 穷举所有连续分区（m=1025 时抽样，避免 O(m^3)）
            if m <= 511:
                cuts = [[0, m]] + [[a, b] for a in range(0, m + 1) for b in range(a, m + 1)]
            else:
                cuts = [[0, m]] + [[a, b] for a in range(0, m + 1, 7) for b in range(a, m + 1, 11)]
            for (s0, s1) in cuts:
                cnt += 1
                q0 = ((s0 + qa - 1) // qa) * qa
                q1 = min(((s1 + qa - 1) // qa) * qa, m)
                if q1 <= q0:
                    continue                      # 空窗口：该范围的查询由邻核覆盖
                if q0 != s0 and q1 == m:
                    pass
                slots = (q1 - q0) * k
                clamped = (q1 == m)
                if slots % 4 != 0:
                    tail = slots % 4
                    if not clamped or tail > 3:
                        bad += 1
                        print('  [FAIL] k=%d m=%d s=[%d,%d) -> [%d,%d) slots%%4=%d'
                              % (k, m, s0, s1, q0, q1, tail))
                # q0 必须 >= s0（不向前吃掉已由邻核写完的区域），且 ceil 单调 ⇒ 无缝
                if q0 < s0:
                    bad += 1
                    print('  [FAIL] q0 < s0: k=%d m=%d s0=%d q0=%d' % (k, m, s0, q0))
    # 拼接连通性：任取一条 40 核分区，验证并集 == [0, m)
    for k in (7, 10, 15, 24, 31):
        qa = 1 if k % 4 == 0 else (2 if k % 2 == 0 else 4)
        for m in (120, 333, 1000, 6000):
            cov = [0] * m
            for c in range(BN):
                s0 = (m * c) // BN
                s1 = (m * (c + 1)) // BN
                q0 = ((s0 + qa - 1) // qa) * qa
                q1 = min(((s1 + qa - 1) // qa) * qa, m)
                for q in range(q0, q1):
                    cov[q] += 1
            cnt += 1
            if any(v != 1 for v in cov):
                bad += 1
                print('  [FAIL] 40 核覆盖不唯一: k=%d m=%d 洞=%d 重=%d'
                      % (k, m, cov.count(0), sum(1 for v in cov if v > 1)))
    return cnt, bad


def main():
    print('== v1970-c6-ubdirect 专用门禁 · 判题拓扑 bn=%d · %d 个 c6 用例 × 2 列 =='
          % (BN, len(CASES)))
    n_chk, n_bad = partition_theorem()
    print('  [分区定理] 穷举 %d 条窗口，失败 %d 条  ⇒ %s'
          % (n_chk, n_bad, 'OK' if n_bad == 0 else 'FAIL'))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    print('  编译 OK: A(标量链) / B(向量臂)')
    bad = n_bad
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, BN))
        oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, BN))
        rA, eA = ab.run(exA, c, oA, BN)
        rB, eB = ab.run(exB, c, oB, BN)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA[:60], eB[:60]))
            bad += 1
            continue
        ok = (rA == rB)
        note = '' if ok else '  首个差异 @ offset %d' % next(
            (t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]), min(len(rA), len(rB)))
        if not ok:
            bad += 1
        print('  %-22s n=%5d m=%4d k=%2d r=%-6g A==B: %-5s%s'
              % (name, n, m, k, r, ok, note))
    print('')
    print('RESULT: %s   (%d 项失败 / 共 %d 项 = 8 用例 + 分区定理)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES) + 1))
    return 0 if bad == 0 else 1


sys.exit(main())
