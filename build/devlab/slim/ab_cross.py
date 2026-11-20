# -*- coding: utf-8 -*-
"""跨包差分 + probe 开关裁决（v373-ntab 基线与 v379-slim 删减版对拍）。

为什么必须要跨包：`build/_suite_vec.py` 只比**同一个包**的 A/B 两列（A = 不定义 RADIUS_HAVE_VEC）。
如果一段代码在**两列里都被删掉**（例如 v379 删 v325 分块臂 —— 它不挂在 RADIUS_HAVE_VEC 下），
那个套件对它零信息。所以这里把 4 个可执行文件一起跑：

    v373_A  v373_B   v379_A  v379_B

判据：同一用例四者逐字节相同（A 列是出厂标量链 = 语义 oracle；B 列是向量臂）。

用法：
    python -B build/devlab/slim/ab_cross.py            # 跨包差分（27 常设用例 + 12 补充用例）
    python -B build/devlab/slim/ab_cross.py probe       # 只答「probe 到底在哪些用例上改变输出」
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_x')
os.makedirs(OUTD, exist_ok=True)
_CACHE = {}


def compose(pkg, vec):
    key = (pkg, vec)
    if key in _CACHE:
        return _CACHE[key]
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/devlab/slim/ab_cross.py）  %s  %s' % (pkg, vec),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tag = '%s_%s' % (pkg.replace('-', '_'), 'B' if vec else 'A')
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, 'B' if vec else 'A'))
    print('  编译 OK: %s' % os.path.basename(exe))
    _CACHE[key] = exe
    return exe


# ---------------- 用例表 ----------------
# 每行是 dict：name/n/m/d/k/r/dtype/ign/same/half + 可选 bx/by（>1 才真正进多批）与 qblk。
#   **注意**：`bn` 参数只是把查询切给多个"核"，它**不产生多批**；`a.bx` 来自用例里的 px 长度
#   ⇒ 要真的走 `seg` 路径必须 `bx>1` 或 `by>1`（case_of 支持这两个参数）。
def _row(name, n, m, d, k, r, dt='f32', ign=False, same=False, half=400,
         bx=1, by=1, qblk=0, bn=1):
    return dict(name=name, n=n, m=m, d=d, k=k, r=r, dtype=dt, ign=ign, same=same,
                half=half, bx=bx, by=by, qblk=qblk, bn=bn)


BASE = [
    _row('n256-d2-k8',        256,   33,  2, 8,  6.0, half=400),
    _row('n257-d3-k32',       257,   97,  3, 32, 6.0, half=400),
    _row('n1025-d2-k8',       1025,  33,  2, 8,  6.0, half=400),
    _row('n1025-d3-k8',       1025,  33,  3, 8,  6.0, half=400),
    _row('n1025-d3-f16-k32',  1025,  97,  3, 32, 6.0, 'f16', half=400),
    _row('n2048-d2-k8',       2048,  33,  2, 8,  6.0, half=400),
    _row('n2049-d2-k16',      2049,  33,  2, 16, 6.0, half=400),
    _row('n4097-d2-k8',       4097,  40,  2, 8,  6.0, half=400),
    _row('n4097-d3-k8',       4097,  40,  3, 8,  6.0, half=400),
    _row('n4097-d2-f16-k8',   4097,  40,  2, 8,  6.0, 'f16', half=400),
    _row('n4097-d3-k64',      4097,  40,  3, 64, 6.0, half=400),
    _row('n16385-d2-k32',     16385, 33,  2, 32, 6.0, half=400),
    _row('dense-d2-n4097',    4097,  33,  2, 8,  2.0, half=4),
    _row('dense-d3-n1025',    1025,  97,  3, 8,  2.0, half=4),
    _row('dense-f16-d2',      4097,  33,  2, 8,  2.0, 'f16', half=4),
    _row('fullk8-d2-n4097',   4097,  4097, 2, 8, 100.0, same=True, half=4),
    _row('fullk64-d3-n1025',  1025,  1025, 3, 64, 100.0, same=True, half=4),
    _row('r0-d2-n4097',       4097,  40,  2, 8,  0.0, half=400),
    _row('r0-d3-n1025',       1025,  97,  3, 8,  0.0, half=400),
    _row('ign-d2-n1025',      1025,  1025, 2, 16, 6.0, ign=True, same=True, half=400),
    _row('ign-d3-n1025-f16',  1025,  1025, 3, 8,  6.0, 'f16', ign=True, same=True, half=400),
    _row('f16-d3-n4097-k32',  4097,  97,  3, 32, 6.0, 'f16', half=400),
    _row('f16-d2-n2049-k4',   2049,  33,  2, 4,  6.0, 'f16', half=400),
    _row('sparse-k64-d2',     2049,  33,  2, 64, 6.0, half=400),
    _row('sparse-k128-d2',    2049,  33,  2, 128, 6.0, half=400),
    _row('m75-k64-d2-n256',   256,   75,  2, 64, 6.0, half=400),
    _row('m75-k128-d2-n256',  256,   75,  2, 128, 6.0, half=400),
]

# v379 删掉的 v325 分块臂唯一可能被走到的格：`!seg && qblk > 0 && n < 256`。
QB_SMALL = [
    _row('qb8-n200-d2-k8',    200,   33,  2, 8,  6.0, qblk=8),
    _row('qb8-n255-d3-k32',   255,   97,  3, 32, 6.0, qblk=8),
    _row('qb4-n199-d2-k64',   199,   40,  2, 64, 6.0, qblk=4),
    _row('qb2-n17-d3-f16',    17,    97,  3, 8,  6.0, 'f16', qblk=2),
    _row('qb8-n1-d2-k4',      1,     33,  2, 4,  6.0, qblk=8),
    _row('qb8-n200-r0',       200,   40,  2, 8,  0.0, qblk=8),
]

# **真多批**：bx>1 / by>1 ⇒ `a.seg = true` ⇒ 向量臂进不去（门是 `!seg || bx==1`），
#   probe 在这里才是活开关（v313 = probe && xbe>xb && n>0）。
SEG = [
    _row('seg-bx4-n1025-d2',  1025,  33,  2, 8,  6.0, bx=4, by=4),
    _row('seg-bx4-n200-d2',   200,   33,  2, 8,  6.0, bx=4, by=4),
    _row('seg-bx4-n4097-d3',  4097,  40,  3, 8,  6.0, bx=4, by=4),
    _row('seg-bx4-f16-d3',    1025,  40,  3, 8,  6.0, 'f16', bx=4, by=4),
    _row('seg-by4-bx1',       1025,  33,  2, 8,  6.0, bx=1, by=4),
    _row('seg-bx8-n2049',     2049,  33,  2, 8,  6.0, bx=8, by=8),
    _row('seg-bx4-dense',     1025,  97,  3, 8,  2.0, bx=4, by=4, half=4),
    _row('seg-bx4-r0',        1025,  33,  2, 8,  0.0, bx=4, by=4),
    _row('seg-bx4-k64-n4097', 4097,  40,  2, 64, 6.0, bx=4, by=4),
]


def run_one(exe, r, probe=0):
    seed = (hash(r['name']) & 0xFFFF) + 7
    _nm, c = ab.case_of(r['name'], r['n'], r['m'], r['d'], r['k'], r['r'],
                        ign=r['ign'], dtype=r['dtype'], seed=seed,
                        same=r['same'], half=r['half'], bx=r['bx'], by=r['by'])
    out = os.path.join(OUTD, '%s.%s.b%d.q%d.p%d.txt' % (
        os.path.basename(exe).replace('.exe', ''), r['name'], r['bn'], r['qblk'], probe))
    return ab.run(exe, c, out, r['bn'], qblk=r['qblk'], probe=probe)


def cross():
    E = {}
    for pkg in ('v373-ntab', 'v379-slim'):
        for vec in (False, True):
            E[(pkg, vec)] = compose(pkg, vec)
    cols = [
        ('v373A', E[('v373-ntab', False)]),
        ('v373B', E[('v373-ntab', True)]),
        ('v379A', E[('v379-slim', False)]),
        ('v379B', E[('v379-slim', True)]),
    ]
    bad = 0
    for grp, table in (('常设 27', BASE), ('v325 分块臂可能格', QB_SMALL), ('真多批 seg (bx>1)', SEG)):
        print('\n---- %s ----' % grp)
        print('  %-22s %s' % ('case', ' '.join('%-6s' % c[0] for c in cols)))
        for row in table:
            res = {}
            for tag, exe in cols:
                r, err = run_one(exe, row)
                if r is None:
                    print('  %-22s %s 运行失败: %s' % (row['name'], tag, err))
                    r = None
                res[tag] = r
            ok = all(v is not None for v in res.values()) and \
                len({v for v in res.values()}) == 1
            if not ok:
                bad += 1
                diff = ''
                for tag, exe in cols[1:]:
                    a, b = res[cols[0][0]], res[tag]
                    if a is not None and b is not None and a != b:
                        lim = min(len(a), len(b))
                        p = next((t for t in range(lim) if a[t] != b[t]), lim)
                        diff += ' %s!=A@%d' % (tag, p)
                print('  %-22s MISMATCH%s' % (row['name'], diff))
            else:
                print('  %-22s 4/4 same  (%d B)' % (row['name'], len(res['v373A'])))
    print('\nCROSS RESULT: %s  (%d 个用例不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad,
             len(BASE) + len(QB_SMALL) + len(SEG)))
    return bad


def probe_table():
    """答：probe 这个开关**在哪些用例上真的改变输出**（probe=0 vs probe=1 逐字节比）。"""
    exB = compose('v373-ntab', True)
    exA = compose('v373-ntab', False)
    rows = BASE + QB_SMALL + SEG
    print('\n==== probe 开关裁决（v373-ntab 基线；B=向量臂，A=标量链）====')
    print('  %-22s %-8s %-8s %-10s %s' % (
        'case', 'B p0==p1', 'A p0==p1', 'B_p0==A_p0', 'verdict'))
    nchg = 0
    for row in rows:
        b0, e0 = run_one(exB, row, probe=0)
        b1, e1 = run_one(exB, row, probe=1)
        a0, e2 = run_one(exA, row, probe=0)
        a1, e3 = run_one(exA, row, probe=1)
        if None in (b0, b1, a0, a1):
            print('  %-22s 运行失败 %s%s%s%s' % (row['name'], e0, e1, e2, e3))
            continue
        sameBB = (b0 == b1)
        sameAA = (a0 == a1)
        if not sameBB or not sameAA:
            nchg += 1
        print('  %-22s %-8s %-8s %-10s %s' % (
            row['name'], sameBB, sameAA, a0 == b0,
            'probe 改输出' if (not sameBB or not sameAA) else 'no-op'))
    print('\n  probe 会改变输出的用例数 = %d / %d' % (nchg, len(rows)))


if __name__ == '__main__':
    if 'probe' in sys.argv:
        probe_table()
    else:
        sys.exit(0 if cross() == 0 else 1)
