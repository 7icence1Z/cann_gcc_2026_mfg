# -*- coding: utf-8 -*-
"""`v1300-us4plana` 的 **自造稠密 fixture A/B 逐字节对拍**（新建脚本，不是常设门禁）。

## 为什么另开一个脚本
常设门禁 `build/_suite_vec.py` 的 29 个用例里，能让新路（`nhx >= 8` 的 4 槽向量写）
**真的跑起来**的只有 3 个 `dense-*` + 1 个 `packofl`（见 `cov.py` ②）。
新路在 k=32/64/256、`bn=40`、f16-D2 这些形状上一次都没被对拍过。
本脚本用 `r=2.0 / half=4`（与门禁 `dense-*` 同口径）把新路压到 100% 查询覆盖，
然后 **A 列（不定义 `RADIUS_HAVE_VEC` = 出厂标量链）vs B 列（定义 = 向量臂）逐字节对拍**，
`bn=1` 与 `bn=40` 各一遍。编译/驱动与门禁**完全相同**（`build/research/2dtile/{shim2dt.h,drv.cpp}`），
只是不注入任何探针。

## 用法
    python -B build\\cb01\\planA\\dense_ab.py [包名，默认 v1300-us4plana]
退出码 0 = 全部用例 A==B。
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1300-us4plana'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
OUTD = os.path.join(HERE, '_denseab')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/cb01/planA/dense_ab.py）  %s  %s'
        % (PKG, 'B 列：向量臂' if vec else 'A 列：标量链'),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tag = 'B' if vec else 'A'
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (PKG, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (PKG, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('%s 列编译失败' % tag)
    return exe


# 与 cov.py ④ 同一张表（覆盖 c1/c3/c6/c7 的形状 + k=8/16/32/64/256 + f32/f16 + D2/D3 + 顶满 K）
DENSE = [
    ('d-c1-d3-f32-k32', 4097, 75, 3, 32, 'f32', 2.0, False, 4),
    ('d-c1-d3-f32-k8-n8k', 8193, 20, 3, 8, 'f32', 2.0, False, 4),
    ('d-c3-f16-d2-k64', 4097, 75, 2, 64, 'f16', 2.0, False, 4),
    ('d-c3b-f16-d3-k64-n257', 257, 75, 3, 64, 'f16', 2.0, False, 4),
    ('d-c6-f32-d2-k16-m520', 4097, 520, 2, 16, 'f32', 2.0, False, 4),
    ('d-c7-f16-d2-k32', 4097, 75, 2, 32, 'f16', 2.0, False, 4),
    ('d-k256-d3-f32', 1025, 75, 3, 256, 'f32', 2.0, False, 4),
    ('d-fullk-k8-d2-n1025', 1025, 1025, 2, 8, 'f32', 100.0, True, 4),
    ('d-f16-d3-k16-ign', 4097, 33, 3, 16, 'f16', 2.0, False, 4),
    ('d-f32-d2-k4', 2049, 33, 2, 4, 'f32', 2.0, False, 4),
]


def main():
    print('== 自造稠密 fixture A/B 逐字节对拍：%s ==' % PKG)
    print('   内核 %s  (%d B)' % (os.path.relpath(KERNEL, ROOT), os.path.getsize(KERNEL)))
    exA = compose(False)
    exB = compose(True)
    print('   A 列（标量链）/ B 列（向量臂）编译 OK')
    bad = 0
    tot = 0
    for (nm, n, m, d, k, dt, r, same, half) in DENSE:
        seed = ((zlib.crc32(nm.encode('utf-8')) & 0xFFFF) + 11) & 0xFFFF
        _nm, c = ab.case_of(nm, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=same, half=half, bx=1, by=1)
        for bn in (1, 40):
            oa = os.path.join(OUTD, '%s.A.%s.bn%d.bin' % (PKG, nm, bn))
            ob = os.path.join(OUTD, '%s.B.%s.bn%d.bin' % (PKG, nm, bn))
            ra = ab.run(exA, c, oa, bn)
            rb = ab.run(exB, c, ob, bn)
            ba = io.open(oa, 'rb').read()
            bb = io.open(ob, 'rb').read()
            tot += 1
            ok = (ba == bb) and bool(ra[0] is not None) and bool(rb[0] is not None)
            if not ok:
                bad += 1
            print('   %-24s bn=%-2d  %s  %d B'
                  % (nm, bn, '逐字节相同' if ok else '❌ 不一致', len(ba)))
    print('')
    print('RESULT: %s   (%d 组不一致 / 共 %d 组)'
          % ('PASS' if bad == 0 else 'FAIL', bad, tot))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
