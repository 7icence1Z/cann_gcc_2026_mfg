# -*- coding: utf-8 -*-
"""v710-cubedist 自造用例门禁（c4/c5 形状）—— 只证语义，不证性能。

为什么必须有：常设门禁 `build/_suite_vec.py` 的 29 个用例里 **没有**
`n>=16384 ∧ k>=64 ∧ D=2 ∧ fp32 ∧ !seg` 这一格（最大是 n=16385 但 k=32），
而 v710 的 Cube 臂**只认这一族形状** ⇒ 29 用例对新增代码零信息。
本脚本照 `_suite_vec.py` 的同一套脚手架（同一份 shim、同一个驱动、同一条 crc32 种子口径）
自造 c4/c5 形状的用例，把「Cube 臂（B 列）」与「逐查询标量链（A 列）」逐字节对拍。

判定：
  * `A==B` = 语义等价（这是唯一的合法性判据）；
  * stderr 里出现 `V710-ARM` = **证明 Cube 臂真的被进入了**（逐字节相等本身证不了这件事：
    不进臂也会相等）。所以 B 列额外带 `-DV710_TRACE`。

用法： python -B handoff\\gpt\\v710_selfcases.py [-v]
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
PKG = 'v710-cubedist'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL
VERBOSE = '-v' in sys.argv

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v710_self')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 用例：前 4 条进 Cube 臂（c4 族），5/6 条是**闸外**（证闸是 fail-closed），
#      7/8 条是 c5 形状（fp16∧D=3）——它们不进本臂，用来证"本包没把 c5 弄坏"。
CASES = [
    # name                     n      m    d  k    r      dtype  ign   same half extra
    ('c4-n20000-d2-k64-tail',  20000, 40,  2, 64,  6.0,  'f32', False, False, 400, {'tailhit': True}),
    ('c4-n16384-d2-k64-dense', 16384, 33,  2, 64,  2.0,  'f32', False, False, 400, {}),
    ('c4-n20000-d2-k64-ign',   20000, 200, 2, 64,  6.0,  'f32', True,  False, 400, {}),
    ('c4-n18000-d2-k128-full', 18000, 200, 2, 128, 100.0, 'f32', False, False, 400, {}),
    ('c4-n20000-d2-k64-r0',    20000, 40,  2, 64,  0.0,  'f32', False, False, 400, {}),
    ('c4-n16383-d2-k64-off',   16383, 40,  2, 64,  6.0,  'f32', False, False, 400, {}),
    ('c5-n61440-d3-f16-k64',   61440, 64,  3, 64,  6.0,  'f16', False, False, 400, {}),
    ('c5-n57344-d3-f16-k128',  57344, 64,  3, 128, 2.0,  'f16', False, False, 400, {}),
]


def compose(vec, tag, extra):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（handoff/gpt/v710_selfcases.py）  %s  %s' % (PKG, tag),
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
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu] + list(extra)
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe   %s' % (PKG, tag, ' '.join(extra)))
    return exe


def main():
    print('== v710 自造用例：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A', [])
    exB = compose(True, 'B', ['-DV710_TRACE'])
    bad = 0
    for (name, n, m, d, k, r, dt, ign, same, half, extra) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, **extra)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, _eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
        if rA is None or rB is None:
            print('  %-24s 运行失败' % name)
            bad += 1
            continue
        same_bytes = (rA == rB)
        entered = 'V710-ARM' in (eB or '')
        tagline = ''
        if not same_bytes:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tagline = '  首个差异 @ offset %d' % p
            bad += 1
        print('  %-24s A==B: %-5s  进臂: %-5s  字节=%d%s'
              % (name, same_bytes, entered, len(rA), tagline))
        if VERBOSE and entered:
            line = [l for l in eB.split('\n') if 'V710-ARM' in l][0]
            print('        %s' % line)
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
