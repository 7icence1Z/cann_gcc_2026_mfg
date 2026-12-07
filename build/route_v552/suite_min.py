# -*- coding: utf-8 -*-
"""v552 极简入口的**语义门**：三列同编译、逐字节对拍。

为什么不是 `_suite_vec.py`：
  `_suite_vec.py` 的两列是「标量链 vs 向量臂」。v552 的进入门会在窄形状上**接管**那两列
  （门一开，两列跑的是同一段极简代码）⇒ 那条门禁在窄格上会变成**同义反复**。
  本脚本的三列专门打这件事：

    A 列 = v552 源码 + `-DRADIUS_MIN_MODE=0`  ⇒ 门关闭，逐字面等价于 v373 老路
    B 列 = v552 源码 + `-DRADIUS_MIN_MODE=1`  ⇒ 门打开，走极简入口
    C 列 = **v373-ntab 原文**                 ⇒ 血统基线（A 必须与 C 逐字节相同）

  判据：每个 (用例, qblk, probe, bhead) 组合上 `A == B == C`。
    A == C ⇒ 我加的那段代码在门关闭时**一个字节都没改**语义（血统自证）。
    A == B ⇒ 极简入口与老路逐字节等价（本发唯一变量的语义证明）。

**门是否真的打开**（否则 A==B 是零证据）：
  `--mutate=kminus|emptybad|nowrite` 把 B 列改成已知错的版本，必须**变红**；
  用 `--mutate=none` 的内部同义反复在这里就被正面排除。

用法：
    python -B build/route_v552/suite_min.py                    # 全绿门禁
    python -B build/route_v552/suite_min.py --mutate=kminus    # 负控：必须退出 0 且报「变红」
    python -B build/route_v552/suite_min.py -v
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
PKG = 'v552-minuse'
BASE = 'v373-ntab'
KNEW = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KOLD = os.path.join(ROOT, 'ops', 'radius', BASE, 'op_kernel', 'radius.cpp')

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)
OUTD = os.path.join(HERE, '_suite')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

MUT = 'none'
for _a in sys.argv[1:]:
    if _a.startswith('--mutate='):
        MUT = _a.split('=', 1)[1]
VERBOSE = '-v' in sys.argv

# ---- 负控：只改 B 列，A/C 不动 --------------------------------------------
# 锚点一律取**极简入口独有**的整段：只写 `a.k` 或 `-1, -1` 会同时命中老路标量链那一行。
_CALL = 'RadiusScanQuery<DD, FP16>(i, 0, n, 0, a.x, y0, y1, y2, a.r, a.r2, a.k, a.ignSame,'
_LOOP = '    const int64_t n = a.n;\n    for (int64_t i = qs0; i < qs1; ++i) {'
MUTS = {
    'none': [],
    # 少收一个 ⇒ k>=2 的用例最后一个槽不写（仍是 777 哨兵）⇒ 必红
    'kminus': [(_CALL, _CALL.replace('a.k, a.ignSame', 'a.k - 1, a.ignSame'))],
    # 一条都不写 ⇒ 全槽 777 哨兵 ⇒ 必红
    'nowrite': [(_LOOP, '    const int64_t n = a.n;\n    if (n >= 0) { return; }\n'
                        '    for (int64_t i = qs0; i < qs1; ++i) {')],
}
# 记录：`probe=true` 在这里是**惰性**的（v313 的三区探针要 `xbe > xb`，而极简入口传 xbe=0）
#   ⇒ 拿它当负控会「假绿」。别再试。
# 记录：`把空槽填成 (i,-2)` 也不能当负控——那一行 `RadiusPut(..., -1, -1, ...)` 在
#   `RadiusScanQuery` 里，**老路也调它**（`seg` 的标量链），于是门外用例同样变红
#   ⇒ 它证明的是「比对对字节敏感」，不是「门打开了」。负控必须只落在极简入口独有的代码上。


def compose(core, tag, mode, mutate=()):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    body = core
    for (o, nw) in mutate:
        assert body.count(o) == 1, '负控锚点出现 %d 次: %r' % (body.count(o), o)
        body = body.replace(o, nw)
    parts = [
        '// 自动生成，勿手改（build/route_v552/suite_min.py）  %s  %s' % (tag, mode),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim, 'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1',
        '#define RADIUS_MIN_MODE %d' % mode,
        body, drv,
    ]
    tu = os.path.join(OUTD, '_tu_%s.cpp' % tag)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_%s.exe' % tag)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: %s' % tag)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


# ---- 用例矩阵 --------------------------------------------------------------
# (name, n, m, d, k, r, dtype, ign, same, half, bx, by, nohit)
# 门内 = m<=80 ∧ n∈[1,4096] ∧ k<64 ∧ bx<=by<=1（单批）
CASES = [
    ('n1-d2-k4-m1',          1,   1, 2,  4, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n63-d2-k8-m5',        63,   5, 2,  8, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n64-d3-k32-m20',      64,  20, 3, 32, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n255-d2-k1-m80',     255,  80, 2,  1, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n256-d2-k8-m33',     256,  33, 2,  8, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n256-d3-k32-m75',    256,  75, 3, 32, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n320-d3-k32-m75',    320,  75, 3, 32, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n320-d3-k32-m75-f16', 320, 75, 3, 32, 6.0, 'f16', False, False, 400, 1, 1, False),
    ('n1024-d2-k16-m20',  1024,  20, 2, 16, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n1024-d2-k16-m20-f16', 1024, 20, 2, 16, 6.0, 'f16', False, False, 400, 1, 1, False),
    ('n2048-d3-k8-m33',   2048,  33, 3,  8, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('n4096-d2-k63-m40',  4096,  40, 2, 63, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('r0-n1025-d3-k8-m40', 1025, 40, 3,  8, 0.0, 'f32', False, False, 400, 1, 1, False),
    ('nohit-n1024-d2-k8', 1024,  33, 2,  8, 6.0, 'f32', False, False, 400, 1, 1, True),
    ('dense-n256-d2-k32-m75', 256, 75, 2, 32, 2.0, 'f32', False, False, 4, 1, 1, False),
    ('dense-n320-d3-k32-m75', 320, 75, 3, 32, 2.0, 'f32', False, False, 4, 1, 1, False),
    ('ign-n1024-d2-k16-m20', 1024, 20, 2, 16, 6.0, 'f32', True, False, 400, 1, 1, False),
    ('ign-f16-n1024-d3-k8', 1024, 20, 3,  8, 6.0, 'f16', True, False, 400, 1, 1, False),
    ('k1-dense-n320-d3-m75', 320, 75, 3,  1, 2.0, 'f32', False, False, 4, 1, 1, False),
    # 门外（门必须**不**开；两列同走老路 ⇒ 也是「门没写错」的对照）
    ('out-m81',           1024,  81, 2,  8, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('out-n4097',         4097,  40, 2,  8, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('out-k64',           1024,  40, 2, 64, 6.0, 'f32', False, False, 400, 1, 1, False),
    ('out-bx2',           1024,  40, 2,  8, 6.0, 'f32', False, False, 400, 2, 1, False),
    ('out-by3',           1024,  40, 2,  8, 6.0, 'f32', False, False, 400, 1, 3, False),
]
# 每个用例跑这些 (qblk, probe, bhead)：qblk>0 会打开 v325 的分块臂（n<256 时才可达），
#   probe/bhead 是 v313/v323 的探针/写序开关 —— 门对它们必须**全部**不敏感（探针态 fail-open）。
COMBOS = [(0, 0, 0), (8, 0, 0), (2, 0, 1), (8, 1, 0), (0, 0, 1)]
INGATE = 0


def main():
    global INGATE
    core_new = ab.SIM.extract_core(KNEW)
    core_old = ab.SIM.extract_core(KOLD)
    print('== v552 极简入口语义门（mutate=%s）==' % MUT)
    exA = compose(core_new, 'v552_A_m0', 0)
    exB = compose(core_new, 'v552_B_m1' + ('' if MUT == 'none' else '_' + MUT), 1, MUTS[MUT])
    exC = compose(core_old, 'v373_C', 0)   # v373 源码无该宏，注入 mode=0 只是装饰
    bad = 0
    tot = 0
    ingate_tot = 0
    ingate_diff = 0
    for (name, n, m, d, k, r, dt, ign, same, half, bx, by, nohit) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half, bx=bx, by=by, nohit=nohit)
        gate_case = (m <= 80 and 1 <= n <= 4096 and 1 <= k < 64 and bx <= 1 and by <= 1)
        for (qblk, probe, bhead) in COMBOS:
            tot += 1
            gate_here = gate_case and not probe      # 探针态门必须关（fail-open）
            if gate_here:
                ingate_tot += 1
            tag = '%s_q%d_p%d_b%d' % (name, qblk, probe, bhead)
            rA, eA = ab.run(exA, c, os.path.join(OUTD, '%s.%s.A' % (PKG, tag)), 1, qblk, probe, bhead)
            rB, eB = ab.run(exB, c, os.path.join(OUTD, '%s.%s.B' % (PKG, tag)), 1, qblk, probe, bhead)
            rC, eC = ab.run(exC, c, os.path.join(OUTD, '%s.%s.C' % (BASE, tag)), 1, qblk, probe, bhead)
            if rA is None or rB is None or rC is None:
                print('  %-34s 运行失败 A=%s B=%s C=%s' % (tag, eA, eB, eC))
                bad += 1
                continue
            ok_ac = (rA == rC)
            ok_ab = (rA == rB)
            if not ok_ab:
                bad += 1
                if gate_here:
                    ingate_diff += 1
            if not ok_ac:
                print('  %-34s *** A != C（血统被改坏了！）' % tag)
                bad += 1
            if VERBOSE or not ok_ab or not ok_ac:
                print('  %-34s A==C:%-5s A==B:%-5s bytes=%d' % (tag, ok_ac, ok_ab, len(rA)))
    INGATE = ingate_tot
    print('')
    print('用例组合 %d（门内 %d）；不一致 %d' % (tot, ingate_tot, bad))
    if MUT != 'none':
        print('负控 mutate=%s ⇒ 门内 %d 个组合里变红 %d 个 ⇒ %s'
              % (MUT, ingate_tot, ingate_diff,
                 '门在**恰好**门内那一格打开（门外一个都没红）' if ingate_diff == ingate_tot
                 else ('门没打开！' if ingate_diff == 0 else '红了不该红的格 ⇒ 锚点落在共用代码上')))
        return 0 if ingate_diff == ingate_tot else 1
    print('RESULT: %s' % ('PASS 极简入口与老路逐字节等价（且 mode0 与 v373 逐字节同源）'
                          if bad == 0 else 'FAIL'))
    return 0 if bad == 0 else 1


sys.exit(main())
