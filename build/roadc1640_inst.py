# -*- coding: utf-8 -*-
"""v1640-cellsplit 的**机制执行计数**（不是性能证据，只证"新分支真的跑了"）。

## 为什么必须另建（AGENTS §9 ⑳ 的两条实例）

* `v1290-qtile8` 七门全绿（含 `bn=40` 8/8）但机制触发 **0** 次、价值 0；
* `v1231-idrow` 七门全绿，新向量写在本机 37 条用例里只真跑 **2** 条。

⇒ "A==B" 只证"两个列输出一致"，不证"我那段代码被执行过"。本脚本走**另一条独立通道**：
给内核编进 `-DRCELL_INSTR`，用 `g_rci[6]` 六个计数器统计**在桩里真实执行到的次数**与
**候选数（before/after）**，跑与 `build/v1032_pc.py` **完全相同**的 8 个 cells 用例（同 seed、同 bn=40）。

计数器含义（内核里 `RCI_INC(i,n)`）：
  0 进细分子路径的次数（每 packet flush 一次）
  1 真正建出子池并复核的子盒数
  2 Σ 父口径候选·查询对（`used*nq`，即**未细分时**要复核的 lane 总量）
  3 Σ 子口径候选·查询对（`usedc*nqc`，即**细分后**实际复核的 lane 总量）
  4 回退父版 `RadiusCellExact` 的次数（门不过）
  5 Σ 走子池的查询数（`nqc`），用于把 2/3 折成"每查询候选数"

关键读数 = `3/2`（候选压缩比，**实测**，替代 v1640 NOTES 里那个几何估计 0.34）
与 `2/5`、`3/5`（同一批查询的**每查询候选数 before/after**，可直接折成复核段 lane 数）。

用法: python -X utf8 -B build/roadc1640_inst.py [包名] [bn]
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

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1640-cellsplit'
BN = int(argv[1]) if len(argv) > 1 else 40
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_roadc1640')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

CASES = [
    ('cells-c4like-k64',    20000,  6000,  2, 64,  6.0, 'f32', False, False, 400),
    ('cells-c4like-dense64', 20000, 6000,  2, 64,  2.0, 'f32', False, False, 4),
    ('cells-c4like-k8',     16384,  6144,  2, 8,   6.0, 'f32', False, False, 400),
    ('cells-c4like-k128',   24576,  6144,  2, 128, 6.0, 'f32', False, False, 400),
    ('cells-c4like-d3-k32', 20000,  6000,  3, 32,  6.0, 'f32', False, False, 400),
    ('cells-c5like-f16-k64', 61440, 5100,  3, 64,  6.0, 'f16', False, False, 400),
    ('cells-c5like-f16-d2', 61440, 5100,  2, 32,  6.0, 'f16', False, False, 400),
    ('cells-ign-k16',       20000, 20000,  2, 16,  6.0, 'f32', True,  True,  400),
]

DUMP = (
    '\n'
    'static long long g_rci[6] = {0,0,0,0,0,0};\n'   # 定义挪到前面，见下
)

DUMPER = (
    '\n'
    'static struct RciDump {\n'
    '    ~RciDump() {\n'
    '        std::fprintf(stderr, "RCI %lld %lld %lld %lld %lld %lld\\n",\n'
    '                     g_rci[0], g_rci[1], g_rci[2], g_rci[3], g_rci[4], g_rci[5]);\n'
    '    }\n'
    '} g_rci_dump;\n'
)


def compose():
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/roadc1640_inst.py）  %s  bn=%d' % (PKG, BN),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        'using namespace AscendC;',
        DUMP,
        '#define RADIUS_HAVE_VEC 1',
        '#define RCELL_INSTR 1',
        core, drv,
        DUMPER,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % PKG)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % PKG)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % PKG)
    return exe


def rci_of(err):
    for line in (err or '').split('\n'):
        t = line.strip()
        if t.startswith('RCI '):
            return [int(x) for x in t.split()[1:7]]
    return None


def main():
    print('== v1640 机制执行计数 · %s · bn=%d （计数器只在 -DRCELL_INSTR 下存在，桩内真执行）==' % (PKG, BN))
    exe = compose()
    tot = [0] * 6
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        out = os.path.join(OUTD, '%s.%s.%d.txt' % (PKG, name, BN))
        r, e = ab.run(exe, c, out, BN)
        if r is None:
            print('  %-22s 运行失败 %s' % (name, (e or '')[:90]))
            continue
        v = rci_of(e)
        if v is None:
            print('  %-22s 没拿到 RCI 行（stderr 前 200 字）' % name)
            print('      ' + (e or '')[:200].replace('\n', ' | '))
            continue
        for i in range(6):
            tot[i] += v[i]
        comp = (float(v[3]) / v[2]) if v[2] else 0.0
        pb = (float(v[2]) / v[5]) if v[5] else 0.0
        pa = (float(v[3]) / v[5]) if v[5] else 0.0
        print('  %-22s 进拆分 %4d  建子池 %4d  回退 %3d | 查询 %6d | 候选/查询 %8.1f → %7.1f  (x%.3f)'
              % (name, v[0], v[1], v[4], v[5], pb, pa, comp))
    comp = (float(tot[3]) / tot[2]) if tot[2] else 0.0
    print('')
    print('  合计: 进拆分 %d  建子池 %d  回退 %d  子池查询 %d  候选对 %d → %d  ⇒ 压缩比 x%.4f'
          % (tot[0], tot[1], tot[4], tot[5], tot[2], tot[3], comp))
    print('  RESULT: %s' % ('MECHANISM RAN' if tot[0] > 0 else 'MECHANISM NEVER RAN'))
    return 0 if tot[0] > 0 else 1


sys.exit(main())
