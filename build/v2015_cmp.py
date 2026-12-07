# -*- coding: utf-8 -*-
"""v2015 覆盖度/等价性核查（一次性诊断脚本，**不是常设门禁**，别写进台账）。

用途：`_suite_cells.py` 的 `A==B` 只证「向量臂 == 标量臂」，**不证新分支真跑了**。
本脚本做两件事（都落在 cells 臂的 D=3 用例上）：

  ① **跨包逐位等价**：`v2015-d3-gmask` 的 B 列输出 vs 基线 `v2014-c3q40-il8` 的 B 列输出
     逐字节相同 ⇒ 新 `GatherMask` 解交错与老 `Gather` 解交错**结果逐位一致**
     （比同包 A==B 更强：A==B 只说明两条臂自洽，跨包比才说明"换了原语但结果没变"）。
  ② **负对照**：把一个**故意写错**的探针包（同一份源码，只把 plane 2 的种子字轮换打乱）
     也跑一遍 ⇒ 只要它的输出与基线**不同**，就证明这条分支**在本地用例里真的被执行**。
     （若它也和基线相同，说明 D=3 用例根本没进 `RadiusCellLoad<3,...>`，本包的一切读数都是零。）

用法: python -X utf8 -B build/v2015_cmp.py <正包名> <探针包名>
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
BASE = 'v2012-cells-il8'      # 本包的"老原语"参照系（v2015 = v2012 + 仅 D3 解交错那一处）
OUTD = os.path.join(HERE, 'v2015_cmp')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# 只取 D=3 的 cells 用例（其余 6 条 D=2 与本包无关，省时间）
CASES = [
    ('cells-c4like-d3-k32',  20000, 6000, 3, 32, 6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100, 3, 64, 6.0, 'f16', False, False, 400),
]
# 顺带一条 D=2 作对照（本包不该影响它 ⇒ 任何包都应 == 基线）
CASES2 = [
    ('cells-c4like-k64',     20000, 6000, 2, 64, 6.0, 'f32', False, False, 400),
]


def build(kernel, tag, pkg=None):
    assert os.path.isfile(kernel), kernel
    pkg = pkg or os.path.basename(os.path.dirname(os.path.dirname(kernel)))
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    parts = [
        '// 自动生成（build/v2015_cmp.py）  %s  %s' % (pkg, tag),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        ab.SIM.extract_core(kernel), drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s_%s.cpp' % (pkg, tag))
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s_%s.exe' % (pkg, tag))
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % pkg)
    return exe


def main():
    argv = [a for a in sys.argv[1:] if not a.startswith('-')]
    good = argv[0] if argv else 'v2015-d3-gmask'
    probe = argv[1] if len(argv) > 1 else None      # 直接给**内核文件路径**（探针不在 ops/radius 里）
    exB = build(os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp'), 'base', BASE)
    exG = build(os.path.join(ROOT, 'ops', 'radius', good, 'op_kernel', 'radius.cpp'), 'good', good)
    exP = build(probe, 'probe', 'probe') if probe else None
    bad = 0
    print('== ① 跨包逐位等价：%s vs 基线 %s ==' % (good, BASE))
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES + CASES2:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        rB, eB = ab.run(exB, c, os.path.join(OUTD, '%s.base.txt' % name), 1)
        rG, eG = ab.run(exG, c, os.path.join(OUTD, '%s.good.txt' % name), 1)
        if rB is None or rG is None:
            print('  %-22s 运行失败 base=%s good=%s' % (name, eB, eG)); bad += 1; continue
        ok = (rB == rG)
        if not ok: bad += 1
        print('  %-22s good==base: %-5s' % (name, ok))
        if exP is not None:
            rP, eP = ab.run(exP, c, os.path.join(OUTD, '%s.probe.txt' % name), 1)
            if rP is None:
                print('  %-22s 探针运行失败 %s' % (name, eP)); bad += 1; continue
            diff = (rP != rB)
            print('  %-22s ② 探针!=基线: %-5s   ← True 才说明这条分支真被触发'
                  % ('', diff))
            if d == 3 and not diff:
                bad += 1
                print('  !!! D=3 用例上探针与基线相同 ⇒ `RadiusCellLoad<%d>` 的 D=3 分支'
                      '在本地用例里**没有执行**，本包读数不可信' % d)
    print('')
    print('RESULT: %s' % ('PASS' if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
