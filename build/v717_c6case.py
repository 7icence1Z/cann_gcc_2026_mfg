# -*- coding: utf-8 -*-
"""v711-c6space 专用语义门禁：A 列（标量链）/ B 列（向量臂）逐字节对拍 + **本包自造用例**。

为什么另开一套：`build/_suite_vec.py` 的 29 个用例里，符合本臂闸（`n∈[1024,8192] ∧ d=2 ∧
k<64 ∧ f32 ∧ r>0 ∧ !seg`）的有 9 个，但它们的 `r/half` 组合未必真正**走进**这个臂
（闸里还有一条「每轴 cell 数 >= 2」，即 `S_axis >= 2.002*r`）。本脚本：

  ① 先用 `-DV711_DBG` 编一列**带探针**的 B 列，逐用例把"臂到底跑没跑"打出来（firing 证据）；
  ② 再跑 29 个既有用例 + 下面 SELF 里自造的 c6 形状（小 `r` ⇒ 密度贴近判题机 c6 的 ρ），
     仍然按**落盘逐字节**判 A==B。

自造用例的动机逐条对齐题面契约（`data/statements.md` L242-L312）：
  · `rho04-*`      : ρ≈0.4%（c6 的 `K/n = 32/8192` 量级）⇒ 本臂**应该**跑主路径
  · `rho1-*`       : ρ≈1%（越过位图散射的盈亏平衡 ~1.5% 的一半）⇒ 压力档
  · `n8191-*`      : 判题 c6 的 `n` 上界（`n < 8192`）
  · `n1024-*`      : 闸的下界（n=1024 正好进门）
  · `n1023-*`      : 闸外一格 ⇒ 必须**逐字节**回退原路（等价性）
  · `allmiss-*`    : 全不中 ⇒ 全 `(-1,-1)`
  · `allhit-*`     : 全中（`same=True`, `r=100`）⇒ 首 K 截断 + 空槽
  · `r0-*`         : `r=0` ⇒ 整段 `(-1,-1)`，本臂必须**不进**
  · `k1-*`         : `k=1`
  · `k63-*`        : `k=63`（`K<64` 上界）
  · `k65-*`        : 闸外（`k>=64`）⇒ 必须回退
  · `ign-*`        : `ignore_same_index` 开（`same=True`，剔除 `j==i`）
  · `half4-*`      : 域宽 8、`r=2` ⇒ `S/r=4` ⇒ NS=4（**小网格**分支）
  · `half800-*`    : 域宽 1600、`r=0.18` ⇒ `S/r≈9000` ⇒ NS=8 封顶（**大网格**分支）
  · `d3-*`         : D=3 ⇒ 闸外，必须回退
  · `multi-*`      : `bx>1`（多批）⇒ 闸外，必须回退
  · `tailhit-*`    : 尾块唯一有效点当命中（验 FAR 投毒不造假命中）

用法：python -B build\\v711_c6case.py [--dbg] [--only 名字子串]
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
PKG = 'v717-spfix'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
OUTD = os.path.join(HERE, 'research', '2dtile', '_c6space_v717')
os.makedirs(OUTD, exist_ok=True)

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

DBG = '--dbg' in sys.argv
TAMPER = '--tamper' in sys.argv
ONLY = None
if '--only' in sys.argv:
    ONLY = sys.argv[sys.argv.index('--only') + 1]

# name, n, m, d, k, r, opts
SELF = [
    ('rho04-d2-n4097-k8',   4097, 4097, 2, 8,  28.0, dict(same=False, half=400)),
    ('rho04-d2-n8191-k32',  8191, 8191, 2, 32, 40.0, dict(same=False, half=400)),
    ('rho1-d2-n8191-k32',   8191, 8191, 2, 32, 63.0, dict(same=False, half=400)),
    ('rho004-d2-n8191-k8',  8191, 8191, 2, 8,  12.6, dict(same=False, half=400)),
    ('n1024-d2-k8',         1024, 1024, 2, 8,  28.0, dict(same=False, half=400)),
    ('n1023-d2-k8',         1023, 1023, 2, 8,  28.0, dict(same=False, half=400)),
    ('n8192-d2-k8',         8192, 8192, 2, 8,  28.0, dict(same=False, half=400)),
    ('allmiss-d2-n4097-k8', 4097, 4097, 2, 8,  0.5,  dict(nohit=True, half=400)),
    ('allhit-d2-n4097-k8',  4097, 4097, 2, 8,  100.0, dict(same=True, half=4)),
    ('allhit-d2-n8191-k4',  8191, 8191, 2, 4,  100.0, dict(same=True, half=4)),
    ('r0-d2-n4097-k8',      4097, 4097, 2, 8,  0.0,  dict(half=400)),
    ('k1-d2-n4097',         4097, 4097, 2, 1,  28.0, dict(same=False, half=400)),
    ('k63-d2-n8191',        8191, 8191, 2, 63, 40.0, dict(same=False, half=400)),
    ('k65-d2-n4097',        4097, 4097, 2, 65, 28.0, dict(same=False, half=400)),
    ('ign-on-d2-n8191-k32', 8191, 8191, 2, 32, 40.0, dict(ign=True, same=True, half=400)),
    ('ign-on-d2-n4097-k8',  4097, 4097, 2, 8,  28.0, dict(ign=True, same=True, half=400)),
    ('half4-d2-n4097-k16',  4097, 4097, 2, 16, 2.0,  dict(same=False, half=4)),
    ('half800-d2-n8191-k16', 8191, 8191, 2, 16, 0.18, dict(same=False, half=800)),
    ('d3-rho04-n8191-k32',  8191, 8191, 3, 32, 40.0, dict(same=False, half=400)),
    ('multi-bx2-d2-n4097',  4097, 4097, 2, 8,  28.0, dict(same=False, half=400, bx=2)),
    ('tailhit-d2-n4097-k8', 4097, 4097, 2, 8,  28.0, dict(tailhit=True, half=400)),
]


def compose(vec, tag, extra=()):
    shim = io.open(ab.SHIM, encoding='utf-8').read()
    drv = io.open(ab.DRV, encoding='utf-8').read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if vec and TAMPER:
        k0 = core.count('(int64_t)-1, (int64_t)-1')
        assert k0 == 1, k0
        core = core.replace('(int64_t)-1, (int64_t)-1', '(int64_t)-2, (int64_t)-2')
        k1 = core.count(', i, jj, a0, b0, a1, b1')
        assert k1 == 1, k1
        core = core.replace(', i, jj, a0, b0, a1, b1', ', i, (int64_t)(jj ^ 1), a0, b0, a1, b1')
    parts = [
        '// 自动生成，勿手改（build/v711_c6case.py）  %s  %s' % (PKG, tag),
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
    cmd = [ab.GXX, '-O2', '-std=c++17', '-w'] + list(extra) + ['-o', exe, tu]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    return exe


def one(exe, name, n, m, d, k, r, opts, out):
    kw = dict(opts)
    bx = kw.pop('bx', 1)
    by = kw.pop('by', 1)
    half = kw.pop('half', 400)
    same = kw.pop('same', False)
    ign = kw.pop('ign', False)
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, seed=seed, same=same, half=half,
                        bx=bx, by=by, **kw)
    qblk = 0
    return ab.run(exe, c, out, 1, qblk)


def main():
    exA = compose(False, 'A')
    exB = compose(True, 'B', ('-DV711_DBG',) if DBG else ())
    bad = 0
    print('== v717-spfix 自造用例 + 既有 29 例（A 列 vs B 列逐字节）==')
    for (name, n, m, d, k, r, opts) in SELF:
        if ONLY and ONLY not in name:
            continue
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = one(exA, name, n, m, d, k, r, opts, oA)
        rB, eB = one(exB, name, n, m, d, k, r, opts, oB)
        if rA is None or rB is None:
            print('  %-24s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        if not ok:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            bad += 1
            print('  %-24s A==B: False  首个差异 @ %d  (%d/%d B)' % (name, p, len(rA), len(rB)))
            if eB:
                sys.stderr.write('    B stderr: %s\n' % (eB or '')[:1500])
        else:
            print('  %-24s A==B: True   字节=%d' % (name, len(rA)))
            if DBG and eB:
                for ln in (eB or '').splitlines():
                    print('      %s' % ln)
    print('')
    print(('TAMPER: %d 例测到本臂写回（阳性点火）/ 共 %d' if TAMPER else
           'RESULT: %s   (%d 个不一致 / 共 %d)')
          % ((bad, len(SELF)) if TAMPER else ('PASS' if bad == 0 else 'FAIL', bad, len(SELF))))
    return 0 if bad == 0 else 1


sys.exit(main())
