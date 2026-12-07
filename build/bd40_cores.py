# -*- coding: utf-8 -*-
"""v1700-bd40 的「bn=40 真跑」证据 + blockDim 前后对照表。

## 为什么需要
`build/_suite_vec.py` / `build/v1032_pc.py` 都**不执行 host**：它们把 blockDim 当参数（`bn`）
直接喂给 driver（`build/research/2dtile/drv.cpp` L148）。所以本包（纯 host 钳位常量）在本地
只能拿到两类证据：

  1. **算术证据**：host L112-152 的语义逐格代入 `m`（AGENTS §0.3）⇒ 八格 blockDim 前后值。
     本脚本直接从两个包的 op_host/radius.cpp 里**读**那一行常量，不硬编码结论。
  2. **拓扑证据**：把 driver 的 `bn` 显式设成 40（判题机拓扑），用 **c1/c7 形状**的 fixture
     跑一遍，报每核查询区间 `ok=0/1` 计数与 `Σnq == m` 校验，并逐字节对拍标量列/向量列。
     ⇒ 回答「40 块是不是静默退化成少数核 / 越界 / 输出变了」。

用法: python -X utf8 -B build/bd40_cores.py [包名]
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, 'research', '2dtile'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1700-bd40'
PARENT = 'v940-c2vec'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'bd40_cores')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

AIV = 40          # 判题机真 AIV 核数（build/cb01/budget/REPORT.md L137）
# AGENTS §0.3 的逐格形状（m/k 为点估计；本表只用于 blockDim 算术与 fixture 造型）
CELLS = [
    ('c1', 75, 32, 3, 'f32', 'narrow'),
    ('c2', 20, 32, 2, 'f32', 'narrow'),
    ('c3', 2048, 64, 2, 'f16', 'wide'),
    ('c4', 22272, 64, 2, 'f32', 'wide'),
    ('c5', 5376, 64, 3, 'f16', 'wide'),
    ('c6', 43264, 16, 2, 'f32', 'wide'),
    ('c7', 75, 32, 3, 'f16', 'narrow'),
    ('c8', 20, 32, 2, 'f16', 'narrow'),
]


def cap_of(pkg):
    """从 host 源里读 `int32_t cap = wide_axis ? block_dim : <N>;` 的 N（不硬编码）。"""
    p = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_host', 'radius.cpp')
    txt = io.open(p, encoding='utf-8').read().split('\n')
    for i, l in enumerate(txt, 1):
        s = l.split('//')[0]
        if 'wide_axis ? block_dim :' in s:
            n = s.split(':')[1].strip().rstrip(';').strip()
            return int(n), 'op_host/radius.cpp:%d' % i
    raise SystemExit('没找到 cap 行: %s' % p)


def bd_table():
    c0, loc0 = cap_of(PARENT)
    c1, loc1 = cap_of(PKG)
    print('== blockDim 算术：AIV=%d，block_dim=min(AIV,m) 再被 narrow 钳位 ==' % AIV)
    print('   %-18s cap=%-3d   %-18s cap=%-3d' % (PARENT, c0, PKG, c1))
    print('   %-18s %-18s' % (loc0, loc1))
    print('   %-4s %-6s %-5s %-7s %-8s %-8s %-7s %-7s %s'
          % ('格', 'm', '轴', 'min(40,m)', 'before', 'after', 'q/核B', 'q/核A', 'Σnq(A)'))
    rows = []
    for (name, m, k, d, dt, ax) in CELLS:
        bd = min(AIV, m)
        before = min(bd, c0) if ax == 'narrow' else bd
        after = min(bd, c1) if ax == 'narrow' else bd
        rows.append((name, m, ax, bd, before, after))
        print('   %-4s %-6d %-5s %-7d %-8d %-8d %-7.2f %-7.2f %d'
              % (name, m, ax, bd, before, after,
                 m / before, m / after, m))
    return rows


def per_core(m, bn):
    """与 kernel L2078-2079 逐字相同的分段：q0=m*bid/bn, q1=m*(bid+1)/bn。"""
    q = [(m * b // bn, m * (b + 1) // bn) for b in range(bn)]
    ok = [1 if b > a else 0 for (a, b) in q]
    tot = sum(b - a for (a, b) in q)
    cover = all(q[i][1] == q[i + 1][0] for i in range(bn - 1)) and q[0][0] == 0 and q[-1][1] == m
    return q, ok, tot, cover


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/bd40_cores.py）  %s  %s' % (PKG, tag),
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
    p = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# name                         n     m   d   k   r    dt    ign   same  half  bx  by  bn
FIX = [
    ('c1-shape-m75-f32-d3',    4096,  75, 3, 32, 6.0, 'f32', False, False, 400, 1, 1, 40),
    ('c1-shape-dense-m75',     4096,  75, 3, 32, 6.0, 'f32', False, False, 4,   1, 1, 40),
    ('c7-shape-m75-f16-d3',    4096,  75, 3, 32, 6.0, 'f16', False, False, 400, 1, 1, 40),
    ('c2-shape-m20-f32-seg',   4096,  20, 2, 32, 6.0, 'f32', False, False, 400, 4, 1, 20),
    ('c8-shape-m20-f16-seg',   4096,  20, 2, 32, 6.0, 'f16', False, False, 400, 1, 4, 20),
]


def main():
    print('==' * 40)
    print('[bd40] %s  ·  bn=40 拓扑真跑 + blockDim 前后表' % PKG)
    print('==' * 40)
    bd_table()
    kd = io.open(KERNEL, 'rb').read()
    import hashlib
    print('\n== 内核与基线逐字节相同？ md5 %s  %d B'
          % (hashlib.md5(kd).hexdigest().upper(), len(kd)))

    hist = {}
    # 逐格每核查询区间（判题机拓扑：c1/c7 用 after，c2/c8 用 before==after）
    print('\n== 每核查询区间（kernel L2078-2079 同式）==')
    for (nm, m, k, d, dt, ax) in CELLS:
        if ax != 'narrow':
            continue
        c0, _ = cap_of(PARENT)
        c1, _ = cap_of(PKG)
        b0 = min(min(AIV, m), c0)
        b1 = min(min(AIV, m), c1)
        for tag, bn in (('before', b0), ('after', b1)):
            q, ok, tot, cover = per_core(m, bn)
            hist.setdefault((nm, tag), (bn, sum(ok), bn - sum(ok), tot, cover))
            print('  %-3s %-7s bn=%-3d ok=1 %d/%d  ok=0 %d   Σnq=%d(==m:%s)  '
                  '区间连续:%s  最长核 %d 条'
                  % (nm, tag, bn, sum(ok), bn, bn - sum(ok), tot, tot == m, cover,
                     max(b - a for (a, b) in q)))

    print('\n== bn 真跑（标量列 A vs 向量列 B 逐字节）==')
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by, bn) in FIX:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, bx=bx, by=by, half=half)
        q, ok, tot, cover = per_core(m, bn)
        oA = os.path.join(OUTD, '%s.%s.%d.A.txt' % (PKG, name, bn))
        oB = os.path.join(OUTD, '%s.%s.%d.B.txt' % (PKG, name, bn))
        rA, eA = ab.run(exA, c, oA, bn)
        rB, eB = ab.run(exB, c, oB, bn)
        st = 'CRASH' if (rA is None or rB is None) else ('OK' if rA == rB else 'DIFF')
        if st != 'OK':
            bad += 1
        hits = 0
        if rA is not None:
            t = [int(x) for x in rA.split()]
            hits = sum(1 for i in range(0, len(t), 2) if t[i] != -1)
        print('  %-24s n=%-5d m=%-4d bn=%-3d A==B:%-5s  ok=1 %2d/%2d ok=0 %2d  '
              'Σnq=%-4d(==m:%s) 非空槽 %d  %s'
              % (name, n, m, bn, st, sum(ok), bn, bn - sum(ok), tot, tot == m, hits,
                 ('' if st == 'OK' else (eA or eB)[:60])))
    print('\nRESULT: %s   (%d 个用例不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(FIX)))
    return 0 if bad == 0 else 1


sys.exit(main())
