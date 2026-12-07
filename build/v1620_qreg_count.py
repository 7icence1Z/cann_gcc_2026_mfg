# -*- coding: utf-8 -*-
"""v1620-us4qreg 的**插桩执行计数**（不是常设门禁，别写进台账）。

为什么必须另写一个：
  `build/_suite_vec.py` 用 `ab.run(exe, case, out, 1)` ⇒ **bn=1**，一条核吃掉全部 m 条查询
  ⇒ 每核 `nq = m`，而本包的闸是 `nq <= QREG_MAX(=8)`。29 个用例的 m 全是 33/40/75/97/257/...
  ⇒ **在常设门禁的口径下本包新分支一次都不会跑**（AGENTS §9 ⑳ 的 `v1290-qtile8` 原形）。
  ⇒ 本脚本就是补那一步：同一批用例在 `bn ∈ {1, 20, 40}` 三种拓扑上各跑一遍，打印
     `g_n_get`/`g_n_set`/`g_n_vec`（shim2dt.h 的三个只读计数器，**不影响输出**）的
     基线 vs 本包差值 ⇒ 差值就是"被删掉的 UB 标量往返次数"，即机制真的跑了几次。

判据（全部本地口径，只证语义与计数，**不许当性能证据**）：
  ① 每个 (包, 用例, bn) 的 A 列（标量链）与 B 列（向量臂）落盘必须逐字节相同；
  ② 本包的 `g_n_get`/`g_n_set` 必须 <= 基线，且在某几个用例上**严格小于**；
  ③ 严格变小的那几行，`ceil(m/bn) <= 8` 必须成立（= 闸打开的理由），反之必须相等。

用法： python -X utf8 -B build\\v1620_qreg_count.py
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')
OUTD = os.path.join(HERE, 'research', '2dtile', '_qreg')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

PKGS = ['v940-c2vec', 'v1620-us4qreg']
BNS = [1, 20, 40]

# 判题机 µs 四格形状（AGENTS §0.3 普查）：
#   c1 = fp32 D=3 k=32 m=75   c7 = fp16 D=3 k=32 m=75
#   c2 = fp32 D=2 k=32 m=20   c8 = fp16 D=2 k=32 m=20
# n 未知 ⇒ 取 3 档（< NB / = NB / > NB），保证分块数与尾块的两种形态都覆盖。
# 另加两条 m 大的，用来证明"闸关着的时候读数逐位不变"（fail-closed 反证）。
CASES = [
    # name                   n     m    d  k   r    dtype  half
    ('c1like-n256-m75-d3k32',   256,  75, 3, 32, 6.0, 'f32', 400),
    ('c1like-n4097-m75-d3k32', 4097,  75, 3, 32, 6.0, 'f32', 400),
    ('c2like-n4097-m20-d2k32', 4097,  20, 2, 32, 6.0, 'f32', 400),
    ('c7like-n4097-m75-d3k32', 4097,  75, 3, 32, 6.0, 'f16', 400),
    ('c8like-n2049-m20-d2k32', 2049,  20, 2, 32, 6.0, 'f16', 400),
    ('dense-m20-d2k32',        2049,  20, 2, 32, 2.0, 'f32', 4),
    ('m33-d2k8',               4097,  33, 2, 8,  6.0, 'f32', 400),
    ('m257-d3k8',              1025, 257, 3, 8,  6.0, 'f32', 400),
]


def compose(pkg, vec, tag):
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/v1620_qreg_count.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    return exe


def parse(err):
    d = {}
    for ln in err.split('\n'):
        for pre in ('STAT ', 'ST2 ', 'GATE '):
            if ln.startswith(pre):
                for it in ln[len(pre):].split():
                    k, v = it.split('=')
                    d[k] = int(v)
    return d


def main():
    exes = {}
    for pkg in PKGS:
        exes[(pkg, 'A')] = compose(pkg, False, 'A')
        exes[(pkg, 'B')] = compose(pkg, True, 'B')
    print('== v1620-us4qreg 插桩计数（shim 计数器；只证语义与计数，不是性能证据）')
    keys = ('get', 'set', 'vec', 'bar')
    rows = {}
    for (name, n, m, d, k, r, dt, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=seed, half=half)
        for bn in BNS:
            nq = -(-m // bn)
            row = {'m': m, 'bn': bn, 'nq': nq}
            for pkg in PKGS:
                oA = os.path.join(OUTD, '%s.%s.b%d.A.txt' % (pkg, name, bn))
                oB = os.path.join(OUTD, '%s.%s.b%d.B.txt' % (pkg, name, bn))
                rA, eA = ab.run(exes[(pkg, 'A')], c, oA, bn)
                rB, eB = ab.run(exes[(pkg, 'B')], c, oB, bn)
                sA = parse(eA)
                sB = parse(eB)
                ok = (rA is not None) and (rB is not None) and (rA == rB)
                row[(pkg, 'ok')] = ok
                row[(pkg, 'raw')] = rB
                for kk2 in keys:
                    row[(pkg, kk2)] = sB.get(kk2, -1)
                    row[(pkg, 'A_' + kk2)] = sA.get(kk2, -1)
            rows[(name, bn)] = row

    hdr = '  %-24s %4s %3s %4s | %s' % ('case', 'm', 'bn', 'nq',
                                        ' '.join('%-11s' % p[-12:] for p in PKGS))
    print(hdr)
    for (name, bn), row in rows.items():
        cells = []
        for pkg in PKGS:
            tag = 'OK' if row[(pkg, 'ok')] else 'DIFF'
            cells.append('%s get=%-5d set=%-4d' % (tag, row[(pkg, 'get')], row[(pkg, 'set')]))
        print('  %-24s %4d %3d %4d | %s' % (name, row['m'], bn, row['nq'], ' | '.join(cells)))

    # ---- 汇总：本包相对基线少掉的 UB 标量往返（同一列同口径相减）----
    print('\n== v1620 − v940：B 列(向量臂) UB 标量读/写次数差（负 = 少做 = 机制真的跑了）==')
    for bn in BNS:
        got = [rows[(nm, b2)] for (nm, b2) in rows if b2 == bn]
        dg = sum(r[('v1620-us4qreg', 'get')] - r[('v940-c2vec', 'get')] for r in got)
        ds = sum(r[('v1620-us4qreg', 'set')] - r[('v940-c2vec', 'set')] for r in got)
        moved = [nm for (nm, b2), r in rows.items() if b2 == bn
                 and (r[('v1620-us4qreg', 'get')] != r[('v940-c2vec', 'get')]
                      or r[('v1620-us4qreg', 'set')] != r[('v940-c2vec', 'set')])]
        print('  bn=%-3d  Δ读=%+6d  Δ写=%+6d   机制真跑的用例 %d/%d %s'
              % (bn, dg, ds, len(moved), len(got), (': ' + ', '.join(moved)) if moved else ''))
        # 对照组：A 列（标量链，**不编译** RadiusGridScan）在两个包之间必须逐值相同。
        #   若 A 列也变了 ⇒ 差异不是本包的机制带来的，而是桩/驱动的非确定性 ⇒ 上面那些 Δ 不作数。
        amoved = [nm for (nm, b2), r in rows.items() if b2 == bn
                  and any(r[('v1620-us4qreg', 'A_' + kk2)] != r[('v940-c2vec', 'A_' + kk2)]
                          for kk2 in keys)]
        print('          对照组 A 列(不编译 GridScan) 变化的用例 %d/%d %s'
              % (len(amoved), len(got), (': ' + ', '.join(amoved)) if amoved else ''))
    bad = sum(1 for r in rows.values() if not r[('v1620-us4qreg', 'ok')]
              or not r[('v940-c2vec', 'ok')])
    print('\nRESULT: %s   (%d 个 (用例, bn) 组合不一致)' % ('PASS' if bad == 0 else 'FAIL', bad))


if __name__ == '__main__':
    main()
