# -*- coding: utf-8 -*-
"""v2009 的**未命中分支**本地兜底检查：`cmpB == false` 那条回退路。

## 为什么需要

`v2009` 的批内比较有两条路：
  * `cmpB == true`（`TbS >= Tb`，即换步长 `as = ceil256(al)` 后批宽不降）；
  * `cmpB == false`（回退父包口径：切片步长仍是 `al`、逐查询 `CompareScalar`，掩码视图恒 0）。
只要求 `al ∈ [1281, 1365]`（例 `al = 1344 ⇒ as = 1536`，`Tb 3 → 2`）才会走第二条，
而那 8 个本地用例的 `al` 都不落在这一段（探针实测 `al ∈ {384,448,512,576,640,1792,1856,1920,1924,2048,2112,2176,2240,2304,2368}`）
⇒ **`cmpB == false` 那条分支在常设门禁里一次都没跑过**（AGENTS §9 ⑳ 同型盲点）。

本脚本把 `cmpB` **强制成 `false`** 再跑同一批用例：
  * 若两条分支都正确，输出必须与交付包**逐字节相同**；
  * 若回退路写错（例如步长还是 `as`、掩码视图偏移没归零），这一格立刻 DIFF。

用法: python -X utf8 -B build/v2009_fallback_check.py [bn]
"""
import importlib.util
import io
import os
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
BN = int(argv[0]) if argv else 40
CHILD = 'v2009-us4-cells-tb'
KERNEL = os.path.join(ROOT, 'ops', 'radius', CHILD, 'op_kernel', 'radius.cpp')
OLD = 'const bool cmpB = (TbS >= Tb);'
NEW = 'const bool cmpB = false;   // [兜底检查] 强制走父包回退路'

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_probe_v2009')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_fb_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',     20000,  6000, 2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000,  6000, 2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',      16384,  6144, 2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',    24576,  6144, 2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32',  20000,  6000, 3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440,  5100, 3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2',  61440,  5100, 2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',        20000, 20000, 2, 16,  6.0, 'f32', True,  True,  400),
]


def variant_kernel(path, tag):
    with io.open(KERNEL, 'r', encoding='utf-8') as f:
        src = f.read()
    if src.count(OLD) != 1:
        raise SystemExit('锚点不唯一：%d' % src.count(OLD))
    src = src.replace(OLD, NEW)
    out = os.path.join(OUTD, 'radius_%s.cpp' % tag)
    with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)
    return out


def compose(kernel, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(kernel)
    parts = ['// 自动生成，勿手改（build/v2009_fallback_check.py）  %s  bn=%d' % (tag, BN),
             ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF, shim,
             'using namespace AscendC;', '#define RADIUS_HAVE_VEC 1', core, drv]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s.exe' % tag)
    return exe


def cmps(err):
    n = 0
    for ln in (err or '').split('\n'):
        if ln.startswith('ST3 '):
            for it in ln[4:].split():
                if it.startswith('cmp='):
                    n = int(it[4:])
    return n


def main():
    print('== v2009 · `cmpB == false` 回退路兜底检查 · bn=%d ==' % BN)
    exA = compose(KERNEL, 'FB_main')
    exB = compose(variant_kernel(KERNEL, 'fb_false'), 'FB_force_false')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        rA, eA = ab.run(exA, c, os.path.join(OUTD, 'FB.%s.main.txt' % name), BN)
        rB, eB = ab.run(exB, c, os.path.join(OUTD, 'FB.%s.false.txt' % name), BN)
        if rA is None or rB is None:
            print('  %-22s 运行失败' % name)
            bad += 1
            continue
        ok = (rA == rB)
        if not ok:
            bad += 1
        print('  %-22s 逐字节相同: %-5s   cmp: 交付包 %d / 强制回退 %d' % (
            name, ok, cmps(eA), cmps(eB)))
    print('')
    print('RESULT: %s   (%d 处不一致 / 共 %d)'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
