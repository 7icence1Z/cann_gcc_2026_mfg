# -*- coding: utf-8 -*-
r"""跨包逐字节黄金对拍：`<包A>` 与 `<包B>` 的**向量列**在同一批 cells 形状上的输出张量必须一字节不差。

## 为什么需要这个（`_suite_cells` 不够）
`build/_suite_cells.py` 证的是**同一包内**「向量臂 == 标量链」，这是自洽性检查。
而 `capacity` / `packet` / `slab` 这类**布局改动**要证的是另一件事：

    **换布局之后，输出张量（m·k·int64 × 2）与改之前逐字节相同。**

本脚本就是那把尺子：两个包的 `op_kernel/radius.cpp` 各自与 `shim2dt.h` 拼成一个 TU，
用 mingw g++ **真编译**成 exe，跑**同一份 case 文件**，把两份输出张量逐 token 对拍。
⇒ 它比"两次 8/8 PASS"强：那个只说明"各自与自己的标量链一致"，
  本脚本直接说明"两个包的输出完全相同"（含 first-K 扫描序、`-1` 尾槽、`ignore_same_index` 剔除）。

## 用法
    python -X utf8 -B build\_golden_cmp.py <包A> <包B>
默认 A=`v870-slim-mech`（当前血统基线），B=待验包。
退出码 0 = 8/8 逐字节相同；1 = 有不一致（会打印首个差异的字节偏移）。

⚠️ 只证**语义**：shim 是伪 UB / 伪向量 API，无排序模型、无对齐规则 ⇒ **不证真机不炸、不证性能**。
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

# 与 `build/_suite_cells.py` 逐字相同的 8 个 cells 形状（含 c4 同类 / c5 同类 / ign）。
# name                       n      m     d   k    r    dtype  ign   same   half
CASES = [
    ('cells-c4like-k64',     20000,  6000, 2,  64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2,  64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2,   8,  6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128,  6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3,  32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3,  64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2,  32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2,  16,  6.0, 'f32', True,  True,  400),
]


def load_ab():
    spec = importlib.util.spec_from_file_location('ab2dt', AB)
    ab = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ab)
    return ab


def build(ab, pkg, outd):
    """把一个包的向量列编成 exe（TU 文件名带包名 + pid ⇒ 不会串味）。"""
    kernel = os.path.join(ROOT, 'ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    assert os.path.isfile(kernel), kernel
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = [
        '// 自动生成，勿手改（build/_golden_cmp.py）  %s' % pkg,
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        core, drv,
    ]
    tu = os.path.join(outd, '_golden_%s.cpp' % pkg)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(outd, '_golden_%s.exe' % pkg)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    md5 = zlib.crc32(open(kernel, 'rb').read()) & 0xFFFFFFFF
    print('  编译 OK: %-22s  kernel crc32=%08X  %d B' % (pkg, md5, os.path.getsize(kernel)))
    return exe


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    pkgA = argv[0] if len(argv) > 0 else 'v870-slim-mech'
    pkgB = argv[1] if len(argv) > 1 else None
    if not pkgB:
        raise SystemExit('用法: python -X utf8 -B build\\_golden_cmp.py <包A> <包B>')

    ab = load_ab()
    outd = os.path.join(HERE, 'research', '2dtile', '_golden')
    os.makedirs(outd, exist_ok=True)
    # 固定临时文件名会让并发/缓存串味（AGENTS §8.3）⇒ 按 pid 区分。
    ab.CASE = os.path.join(outd, '_case_%d.txt' % os.getpid())

    print('=' * 100)
    print('[golden] 逐字节跨包对拍  A=%s  B=%s' % (pkgA, pkgB))
    print('=' * 100)
    exA = build(ab, pkgA, outd)
    exB = build(ab, pkgB, outd)

    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(outd, '%s.%s.A.txt' % (pkgB, name))
        oB = os.path.join(outd, '%s.%s.B.txt' % (pkgB, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        if ok:
            print('  %-22s 逐字节相同  %d B' % (name, len(rA)))
            continue
        bad += 1
        off = next((t for t in range(min(len(rA), len(rB))) if rA[t] != rB[t]),
                   min(len(rA), len(rB)))
        ta, tb = rA.split(), rB.split()
        nbad = sum(1 for x, y in zip(ta, tb) if x != y)
        print('  %-22s **DIFF**  len %d/%d  首差 @ %d  token 差 %d'
              % (name, len(rA), len(rB), off, nbad))
        ti = off
        for j in range(max(0, ti // 8 - 3), min(len(ta), ti // 8 + 4)):
            xa = ta[j] if j < len(ta) else '-'
            xb = tb[j] if j < len(tb) else '-'
            mark = '   <<<' if xa != xb else ''
            print('        slot %-6d A=%-22s B=%-22s%s' % (j, xa, xb, mark))

    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
