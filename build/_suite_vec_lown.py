# -*- coding: utf-8 -*-
"""向量臂回归套件（常设门禁）：把「向量臂输出」与「标量链输出」逐字节对拍。

为什么需要：hostsim 只抽 [CORE-BEGIN]..[CORE-END] 且**不定义** RADIUS_HAVE_VEC
  ⇒ pre_submit 的 S1–S6 **从不编译向量段** ⇒ 任何改在 RadiusGridScan / RadiusVecGateScan /
  RadiusRunBurst 里的东西，本地门禁对它零信息（今天已经有 3 发 RE 是这么上的机）。
本套件借 build/research/2dtile 的脚手架（shim2dt.h 里 Gather/GatherMask/CompareScalar/
  WholeReduceMax/Cast/Mul/DataCopyPad 都是**真语义实现**，不是声明）编两列：

  A 列 = 同一份内核，**不定义** RADIUS_HAVE_VEC ⇒ 逐查询标量链（出厂路径）
  B 列 = 同一份内核，**定义**   RADIUS_HAVE_VEC ⇒ 向量臂（GridScan + VecGateScan / RunBurst）

判据：所有用例 A 与 B 落盘**逐字节相同**。

用途：
  ① 证明"向量臂 ≡ 标量链"这个前提在当前基点上成立（前提破了，后面所有向量改动都不可信）；
  ② 任何要发炮的向量改动，先在本套件上跑，跑过再发（这是 RE/WA 的第一道闸）。

用法： python -B build\\_suite_vec.py [包名，默认 v373-ntab] [-v]

⭐ 本文件是 `build/_suite_vec.py` 的**副本**（第 161 炮之后的 `v380-lown` 专用门禁），
   共享那份**一个字都不许改**。差异只有三处：
   ① 默认包名 `v380-lown`；② 产物目录 `_suite_lown`（不与共享那份互相覆盖）；
   ③ 用例表尾部追加 17 个 **低 n 用例**（`n ∈ {32,63,64,96,128,200,255}`）。
   为什么需要：共享的 27 格最小 n 是 256，而 `v380-lown` 的唯一变量正是把
   「向量臂进臂门」`a.n >= 256` 降到 `a.n >= 64` ⇒ 它**只**在 `n < 256` 时才有行为差异
   ⇒ **共享 27/27 对这一炮完全无信息**（对 v373 是精确 no-op）。低 n 格就是这一炮的门禁。
   控制臂：`n = 32 / 63` 仍在 `n < 64`，A 列与 B 列都走标量链 ⇒ A==B 是**同义反复**，
   只用来证明"低 n 用例本身构造正确"，不作为机制证据。
"""
import importlib.util
import io
import os
import subprocess
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
PKG = argv[0] if argv else 'v380-lown'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_lown')
os.makedirs(OUTD, exist_ok=True)


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/_suite_vec.py）  %s  %s' % (PKG, tag),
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


# 用例矩阵：全部 bx=by=1（非多批）⇒ 向量臂的进入门 `(!seg || bx==1) && n>=256` 会打开。
#   n 覆盖：< NB（2048，考 ntab 收窄）、= NB、> NB（考分块与尾块）
#   d：2 / 3（D=3 是 fp16 与 c1/c5/c7 的形态）
#   k：4 / 8 / 32 / 64（K>=64 那一族）
#   r：稀疏 6.0 / 稠密 2.0 / r=0（整段空槽）
CASES = [
    # name                 n      m    d  k   r     dtype  ign  same half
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
    # [v379 · 填充率门] 稀疏 + K>=64 的两格：不走它们就测不到「每查询后缀 DMA」那条臂
    ('sparse-k64-d2-n2049',  2049, 33, 2, 64, 6.0,  'f32', False, False, 400),
    ('sparse-k128-d2-n2049', 2049, 33, 2, 128, 6.0, 'f32', False, False, 400),
    ('m75-k64-d2-n256',    256,  75, 2, 64, 6.0,  'f32', False, False, 400),
    ('m75-k128-d2-n256',   256,  75, 2, 128, 6.0, 'f32', False, False, 400),
    # [v379 · 批宽/溢出门] 实测 c_q ≈ 25000/half：half=200 ⇒ c_q≈125 贴槽宽 128
    #   ⇒ 同一块里既有打包、又有溢出回退；n=4097 ⇒ 2 整块 + 1 尾块、m=33 ⇒ 每块多次冲刷
    #   ⇒ 强制"冲刷必须早于回退基链"的写序（段序 = 块升序+查询升序）。
    ('packmix-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 200),
    # 同上去饱和：half=100 ⇒ c_q≈250 ≫ 128 ⇒ 每一对都走"先冲刷、再回退基链"，打包槽一次不写。
    ('packofl-d2-n4097',   4097, 33, 2, 16, 6.0, 'f32', False, False, 100),

    # ================= [v380 · 低 n 门] 追加区 =================
    # 变量：`radius.cpp` L1226 / L1245 的进臂门 `a.n >= 256` → `a.n >= 64`。
    # ⇒ **只有 n < 256 的格能看见差异**；共享 27 格最小 n = 256，对这一炮零信息。
    # 注意：L1234 / L1251 的**内层** `a.n >= 256` 未动 ⇒ n ∈ [64,256) 进的是
    #   `RadiusVecGateScan(Half)`（门控臂），**不是** `RadiusGridScan`（稠密臂）。
    #   本表因此同时覆盖两条臂各自会被走到的形态。
    # 控制臂（A==B 属同义反复，只证明用例本身构造正确）：
    ('lown032-d2-f16',     32,   33, 2, 8,  6.0, 'f16', False, False, 400),
    ('lown063-d2-f16',     63,   33, 2, 8,  6.0, 'f16', False, False, 400),
    # 新边界与全档：fp16 D=2 是 c8 的形态
    ('lown064-d2-f16',     64,   33, 2, 8,  6.0, 'f16', False, False, 400),
    ('lown096-d2-f16',     96,   33, 2, 8,  6.0, 'f16', False, False, 400),
    ('lown128-d2-f16',     128,  33, 2, 8,  6.0, 'f16', False, False, 400),
    ('lown200-d2-f16',     200,  33, 2, 8,  6.0, 'f16', False, False, 400),
    ('lown255-d2-f16',     255,  33, 2, 8,  6.0, 'f16', False, False, 400),
    # K>=64 族（低 n 下必然出现"命中数 < K"⇒ 空槽/尾段那一段要逐字节相同）
    ('lown255-d2-f16-k64', 255,  33, 2, 64, 6.0, 'f16', False, False, 400),
    # D=3 族（c1/c5/c7 的形态）
    ('lown064-d3-f16',     64,   33, 3, 8,  6.0, 'f16', False, False, 400),
    ('lown128-d3-f16',     128,  33, 3, 32, 6.0, 'f16', False, False, 400),
    ('lown200-d3-f16',     200,  33, 3, 8,  6.0, 'f16', False, False, 400),
    ('lown255-d3-f16',     255,  33, 3, 8,  6.0, 'f16', False, False, 400),
    # fp32 族
    ('lown064-d2-f32',     64,   33, 2, 8,  6.0, 'f32', False, False, 400),
    ('lown200-d2-f32',     200,  33, 2, 8,  6.0, 'f32', False, False, 400),
    ('lown255-d3-f32',     255,  33, 3, 8,  6.0, 'f32', False, False, 400),
    # 稠密（r=2.0）：低 n 下"块门"几乎必然打开，走的是逐点复核那段
    ('lown128-d2-f16-dense', 128, 33, 2, 8, 2.0, 'f16', False, False, 4),
    # r=0：整段空槽（写 `(-1,-1)` 的那条路）
    ('lown255-d2-f32-r0',  255,  33, 2, 8,  0.0, 'f32', False, False, 400),
    # ign + same：剔除路（m=n ⇒ 每点既是查询也是候选）
    ('lown200-d2-f16-ign', 200,  200, 2, 16, 6.0, 'f16', True,  True,  400),
]


def main():
    print('== 套件：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad, skip = 0, 0
    for (name, n, m, d, k, r, dt, ign, same, half) in CASES:
        seed = (hash(name) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, ign=ign, dtype=dt, seed=seed,
                            same=same, half=half)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, 1)
        rB, eB = ab.run(exB, c, oB, 1)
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
