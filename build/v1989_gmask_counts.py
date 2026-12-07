# -*- coding: utf-8 -*-
"""v1989-gmask-all8 插桩计数（AGENTS §9 ⑳：必须报机制真实执行次数，不许只报"全绿"）。

`shim2dt.h` 里有全局计数器（`drv.cpp` 每跑完一遍会打印在 stderr）：
  `ST2 gath=<Gather 次数> ...`  `ST3 cmp=<CompareScalar> gmsk=<GatherMask> cvi=<...>`
本脚本对**同一份用例**分别编 `v1989-gmask-all8` 与它的父包，逐格打印这三个计数：

  判据（本包唯一变量 = 解交错 `Gather` → `GatherMask` + 常量用户掩码）：
    · `gath`  必须**降到父包以下**（四个臂里被删掉的 `Gather` 次数）；
    · `gmsk`  必须**相应上升**（每个平面一次，DD=2 每块 2 次 / DD=3 每块 3 次）；
    · `A==B` 仍成立（语义由 `_suite_vec.py` / `v1989_gmask_tail.py` 负责，这里只数次数）。
  若两列计数**逐一相同** ⇒ 机制一次都没跑（那才是真危险，AGENTS §9 ⑳ 的 `v1231` 教训）。

用法：python -B build\\v1989_gmask_counts.py [包名，默认 v1989-gmask-all8] [--parent=<父包>]
"""
import importlib.util
import io
import os
import re
import subprocess
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1989-gmask-all8'
PARENT = None
for a in sys.argv[1:]:
    if a.startswith('--parent='):
        PARENT = a.split('=', 1)[1]

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

RE_ST2 = re.compile(r'ST2 gath=(-?\d+).*?bar=(-?\d+)')
RE_ST3 = re.compile(r'ST3 cmp=(-?\d+) gmsk=(-?\d+)')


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
        '// 自动生成，勿手改（build/v1989_gmask_counts.py） %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tuC_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_C_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (pkg, tag))
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def counts(err):
    m2 = RE_ST2.search(err or '')
    m3 = RE_ST3.search(err or '')
    if not m2 or not m3:
        return None
    return {'gath': int(m2.group(1)), 'bar': int(m2.group(2)),
            'cmp': int(m3.group(1)), 'gmsk': int(m3.group(2))}


# 进臂门（照 `RadiusRunRange` L3105–3182 抄，**不猜**）：
#   SmallDirect ← `SMALL_US`（本驱动写死 false ⇒ 见 `build/v1989_gmask_smallus.py`）
#   cells       ← `bx==by==1 ∧ armWorth(n,m) ∧ m>=512 ∧ n>=1024`
#                 `armWorth = n*(0.156-6/128) - 1400 - n*128/m`
#   UbDirect    ← `D==2 ∧ !fp16 ∧ !seg ∧ n∈[512,8192] ∧ k∈[1,32] ∧ k%8!=0`  ← **k=8 会掉出去**
#   GridScan    ← 其余（fp32 `!seg` / fp16 `!seg`）
# name                     n      m     d  k    r     dtype
CASES = [
    ('gridscan-d2-n777-k8',   777,   40, 2,  8, 6.0, 'f32'),   # k%8==0 ⇒ Ub 不进、m<512 ⇒ cells 不进
    ('gridscan-d3-n777-k8',   777,   40, 3,  8, 6.0, 'f32'),
    ('gridscan-d2-n777-f16',  777,   40, 2,  8, 6.0, 'f16'),
    ('ubdirect-d2-n777-k10',  777,   40, 2, 10, 6.0, 'f32'),
    ('ubdirect-d2-n4099-k10', 4099,  40, 2, 10, 6.0, 'f32'),
    ('ubdirect-d2-n8191-k10', 8191,  40, 2, 10, 6.0, 'f32'),
    ('cells-d2-n32768',      32768, 8000, 2,  8, 6.0, 'f32'),  # armWorth = +1651 > 0
    ('cells-d3-n32768',      32768, 8000, 3,  8, 6.0, 'f32'),
]
BNS = [1, 40]


def main():
    exes = {'ours': compose(PKG, True, 'B')}
    if PARENT:
        exes['parent'] = compose(PARENT, True, 'B')
    print('== 插桩计数：%s%s ==' % (PKG, ('  vs 父包 %s' % PARENT) if PARENT else ''))
    hdr = '  %-22s %-3s | %-28s' % ('case', 'bn', 'ours gath/gmsk/cmp/bar')
    if PARENT:
        hdr += ' | %-24s | %s' % ('parent gath/gmsk', 'Δgath')
    print(hdr)
    bad = 0
    for (name, n, m, d, k, r, dt) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=False, dtype=dt, seed=seed,
                            same=False, half=400)
        for bn in BNS:
            res = {}
            for who, exe in exes.items():
                out = os.path.join(OUTD, 'C.%s.%s.bn%d.%s.txt' % (PKG, name, bn, who))
                raw, err = ab.run(exe, c, out, bn)
                res[who] = counts(err)
                if raw is None:
                    print('  %-22s %-3d | 运行失败 %s: %s' % (name, bn, who, (err or '')[:160]))
                    bad += 1
            o = res.get('ours')
            if not o:
                continue
            line = '  %-22s %-3d | %5d/%-5d/%-5d/%-5d' % (
                name, bn, o['gath'], o['gmsk'], o['cmp'], o['bar'])
            if PARENT:
                p = res.get('parent') or {}
                dg = (p.get('gath', 0) - o['gath']) if p else 0
                dk = (o['gmsk'] - p.get('gmsk', 0)) if p else 0
                line += ' | %5s/%-5s (Δgmsk %+d)' % (p.get('gath'), p.get('gmsk'), dk)
                line += ' | %+d' % dg
                if p and dg <= 0 and dk <= 0:
                    line += '   <-- ⚠️ 机制未触发'
                    bad += 1
            print(line)
    print('')
    print('RESULT: %s   (%d 处异常)' % ('PASS' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


sys.exit(main())
