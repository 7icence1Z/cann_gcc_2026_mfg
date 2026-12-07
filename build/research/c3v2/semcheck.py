# -*- coding: utf-8 -*-
"""c3v2 语义门禁：`build/_suite_vec.py` 的**路径改写克隆**（原脚本把包路径硬编码成
`ops/radius/<PKG>/op_kernel/radius.cpp` 并 assert，**没有** `--pkg-dir` / 环境变量覆盖口
⇒ 无法对 `build/research/c3v2/pkg/` 用；而且硬规则不许往 `ops/` 里写）。

做法：**逐段复用** `build/research/2dtile/ab2dt.py` 的现成件——
  `SHIM`（shim2dt.h：Gather/GatherMask/CompareScalar/WholeReduceMax/Cast/Mul/DataCopyPad 都是真语义）、
  `DRV`、`SIM.PRELUDE/HELPER/HALF_REF/extract_core`、`case_of`、`run`、`GXX`。
只改两件事：① `KERNEL` 指向暂存包；② 用例表追加 c3 真形状（fp16 · D=2 · K=64 · m=1210 · n=5800）。

A 列 = 不定义 RADIUS_HAVE_VEC（逐查询标量链 = 出厂路径）
B 列 = 定义 RADIUS_HAVE_VEC  （向量臂 = RadiusGridScan，本包唯一变量所在）
判据 = 两列落盘**逐字节相同**。

用法：python -X utf8 -B build\\research\\c3v2\\semcheck.py [-v] [--only c3]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
AB = os.path.join(ROOT, 'build', 'research', '2dtile', 'ab2dt.py')
PKG = 'c3v2'
KERNEL = os.environ.get('C3V2_KERNEL') or os.path.join(HERE, 'pkg', 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())   # 并行跑不互相覆写（_suite_vec 的坑）

VERBOSE = '-v' in sys.argv
ONLY_C3 = '--only' in sys.argv and 'c3' in sys.argv[sys.argv.index('--only') + 1:]


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/research/c3v2/semcheck.py）%s  %s' % (PKG, tag),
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
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# 全表 = `build/_suite_vec.py` 的 29 格（原样照抄，保证与常设门禁同口径）
CASES_ALL = [
    ('n256-d2-k8',         256,   33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n257-d3-k32',        257,   97,  3, 32, 6.0,  'f32', False, False, 400),
    ('n1025-d2-k8',        1025,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-k8',        1025,  33,  3, 8,  6.0,  'f32', False, False, 400),
    ('n1025-d3-f16-k32',   1025,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('n2048-d2-k8',        2048,  33,  2, 8,  6.0,  'f32', False, False, 400),
    ('n2049-d2-k16',       2049,  33,  2, 16, 6.0,  'f32', False, False, 400),
    ('n4097-d2-k8',        4097,  40,  2, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d3-k8',        4097,  40,  3, 8,  6.0,  'f32', False, False, 400),
    ('n4097-d2-f16-k8',    4097,  40,  2, 8,  6.0,  'f16', False, False, 400),
    ('n4097-d3-k64',       4097,  40,  3, 64, 6.0,  'f32', False, False, 400),
    ('n16385-d2-k32',      16385, 33,  2, 32, 6.0,  'f32', False, False, 400),
    ('dense-d2-n4097',     4097,  33,  2, 8,  2.0,  'f32', False, False, 4),
    ('dense-d3-n1025',     1025,  97,  3, 8,  2.0,  'f32', False, False, 4),
    ('dense-f16-d2-n4097', 4097,  33,  2, 8,  2.0,  'f16', False, False, 4),
    ('fullk8-d2-n4097',    4097,  4097, 2, 8, 100.0, 'f32', False, True,  4),
    ('fullk64-d3-n1025',   1025,  1025, 3, 64, 100.0, 'f32', False, True,  4),
    ('r0-d2-n4097',        4097,  40,  2, 8,  0.0,  'f32', False, False, 400),
    ('r0-d3-n1025',        1025,  97,  3, 8,  0.0,  'f32', False, False, 400),
    ('ign-d2-n1025',       1025,  1025, 2, 16, 6.0, 'f32', True,  True,  400),
    ('ign-d3-n1025-f16',   1025,  1025, 3, 8,  6.0, 'f16', True,  True,  400),
    ('f16-d3-n4097-k32',   4097,  97,  3, 32, 6.0,  'f16', False, False, 400),
    ('f16-d2-n2049-k4',    2049,  33,  2, 4,  6.0,  'f16', False, False, 400),
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,   75,  2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,   75,  2, 128, 6.0, 'f32', False, False, 400),
    ('packmix-d2-n4097',   4097,  33,  2, 16, 6.0,  'f32', False, False, 200),
    ('packofl-d2-n4097',   4097,  33,  2, 16, 6.0,  'f32', False, False, 100),
]

# [c3v2] 追加：c3 真形状（fp16 · D=2 · K=64 · 满密度 ⇒ 空槽尾段对每条查询为空 = pre0 的靶格）
#   以及 D=3 的同构对照（c5 的形态类）。
CASES_C3 = [
    ('c3true-d2-f16-k64',  5800,  1210, 2, 64, 100.0, 'f16', False, False, 4, 40),
    ('c3true-d3-f16-k64',  5800,  1210, 3, 64, 100.0, 'f16', False, False, 4, 40),
]

CASES = CASES_C3 if ONLY_C3 else (CASES_ALL + CASES_C3)


def main():
    print('== c3v2 语义套件  %s  (%d 个用例 × 2 列) ==' % (KERNEL, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad, skip = 0, 0
    for row in CASES:
        # 第 11 项（可选）= bn（核数）。默认 1；c3 真形状必须用 40，
        #   否则 nq = min(m, QM=512) = 512 ⇒ nslot = 512*64 = 32768 > WSLOT ⇒ `bs` 假
        #   ⇒ burst 路根本不进（2026-11-21 用"把 row0 写成 i+1"的故意错包证过这一点：
        #   bn=1 时错包照样 A==B，bn=40 时立刻 A!=B）。
        name, n, m, d, k, r, dt, ign, same, half = row[:10]
        bn = row[10] if len(row) > 10 else 1
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7   # crc32：跨进程可复现
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, bn)
        rB, eB = ab.run(exB, c, oB, bn)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        same_bytes = (rA == rB)
        tagline = ''
        if not same_bytes:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tagline = '  首个差异 @ offset %d' % p
            bad += 1
        elif VERBOSE:
            tagline = '  字节=%d' % len(rA)
        print('  %-22s A==B: %-5s%s' % (name, same_bytes, tagline))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
