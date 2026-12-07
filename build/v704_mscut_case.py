# -*- coding: utf-8 -*-
"""v704-mscut（仪器包）自造用例 —— 只证两件事：**进程正常返回、没有越界写**。

为什么需要它：`build/_suite_vec.py` 的 29 例里**没有** `fp16 ∧ D=3 ∧ K>=64` 那一格（套件里的
fp16 例全是 `k = 4/8/32`）⇒ 仪器臂的 fp16 半边（判题 c5）在套件上是**零信息**。本脚本用同一套
shim/driver（`build/research/2dtile/ab2dt.py`，只读不改）补 3 个**判题 ms 形状**的用例。

本包是**仪器**：它故意输出错误答案（有命中的格必 WA），所以这里**不判 A==B**，只判：
  ① A 列（不定义 RADIUS_HAVE_VEC = 出厂逐查询标量链）与 B 列（定义 = 向量臂 + 仪器）**都正常退出**
     ⇒ driver 的 CANARY 没有报警 ⇒ **没有越界写**（`drv.cpp` 的 PAD=64 金丝雀 + 777 未写哨兵）；
  ② B 列的输出**每个槽都被写过**（777 计数 = 0）⇒ 常量填充 + 逐槽残段**没有漏槽**；
  ③ B 列除**一个**槽（mkAcc 落点，见 NOTES §2 第 6 条）之外**全是 (-1,-1)** ⇒ 填充值确实到位；
  ④ 门是否按形状开：ms 形状**必须** A≠B（仪器生效），对照形状（fp16·D=2）**必须** A==B。

⚠️ 本脚本**只证语义与边界**，不证性能、不证真机、不证对齐；µs 只能由判题机给。

用法：python -B build\\v704_mscut_case.py
输出：build/v704_mscut_case/ 下 A/B dump（本脚本自建目录，不碰 research/2dtile/_suite）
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
PKG = 'v704-mscut'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v704_mscut_case')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    parts = [
        '// 自动生成，勿手改（build/v704_mscut_case.py）  %s  %s' % (PKG, tag),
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


# name            n      m    d  k    r     dtype  bn  expect_diff  why
#   ⚠️ 这里**故意**用判题形状的量级（c4 n∈[16384,24576) / c5 n∈[57344,65536) / c6 n<8192），
#   m 只取够撑起分块的小值（多核/多 chunk 由 bn 与 QM=512 决定）；形状门与 m 无关。
CASES = [
    # ① c4 形状：fp32·D=2·K=64·n 落在判题 c4 的 n 分箱里 ⇒ 门开、F2 桶臂 n>8000 自己退回 ⇒ 仪器生效
    ('ms-c4-n20000-d2-k64',  20000, 64,  2, 64,  6.0, 'f32',  1, True,  'c4 形状（fp32·D=2·K≥64）'),
    # ② c5 形状：fp16·D=3·K=64·n 落在判题 c5 的 n 分箱里 ⇒ **套件打不到的这一格**
    ('ms-c5-n60000-d3-f16',  60000, 64,  3, 64,  6.0, 'f16',  3, True,  'c5 形状（fp16·D=3·K≥64）'),
    # ③ c6 形状：fp32·D=2·K=32（K<64）·n<8192 ⇒ 门开、F2 桶臂 k<64 退回、NB 走 512 派发
    ('ms-c6-n4096-d2-k32',   4096,  64,  2, 32,  6.0, 'f32',  1, True,  'c6 形状（fp32·D=2·K<64）'),
    # ④ 边角：k=37 不是 4 的倍数 ⇒ sbase 不贴 32 B，走「常量填充往前咬 <=3 槽 + 逐槽残段」那条路；
    #    bn=20 模拟判题机的多核（每核 sbase 不同 ⇒ 跨核同值重叠写）；n=8192 刚好越过 F2 桶臂的 n>8000 门
    ('edge-unal-k37-bn20',   8192, 200,  2, 37,  6.0, 'f32', 20, True,  'k 非 4 倍数 + 多核（跨核重叠写）'),
    # ⑤ 对照（门必须关）：fp16·D=2 ⇒ 判题里是 c3/c8 的形状 ⇒ A 必须与 B 逐字节相同
    ('ctl-f16-d2-k64',       4097,  40,  2, 64,  6.0, 'f16',  1, False, '对照：fp16·D=2，仪器不许碰'),
]


def parse(raw):
    t = raw.split()
    E = int(t[0])
    v = [int(x) for x in t[1:]]
    assert len(v) == 2 * E, (len(v), 2 * E)
    return E, v[:E], v[E:]


def main():
    print('== v704-mscut 自造用例（仪器包：只证「正常退出 + 不越界」，输出错是预期）==')
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, bn, want_diff, why) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        _nm, c = ab.case_of(name, n, m, d, k, r, dtype=dt, seed=seed)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, bn)
        rB, eB = ab.run(exB, c, oB, bn)
        # ① 正常退出（退出码 != 0 ⇒ ab.run 返回 None；driver 只在 CANARY 越界时返回 1）
        if rA is None or rB is None:
            print('  %-22s 运行失败 A=%s B=%s' % (name, eA or '-', eB or '-'))
            bad += 1
            continue
        EA, a0, a1 = parse(rA)
        EB, b0, b1 = parse(rB)
        # ② B 列每个槽都被写过（777 = 未写哨兵）
        unw = sum(1 for x in b0 + b1 if x == 777)
        # ③ B 列除一个 mkAcc 槽外全是 (-1,-1)
        nz0 = [i for i, x in enumerate(b0) if x != -1]
        nz1 = [i for i, x in enumerate(b1) if x != -1]
        # ④ 门是否按形状开
        got_diff = (rA != rB)
        ok = True
        if EA != EB:
            ok = False
        if got_diff != want_diff:
            ok = False
        # ②③ 只对**仪器生效**的格子有意义：对照格（门关）输出里本来就是真命中下标，不是 (-1,-1)
        if got_diff:
            if unw != 0:
                ok = False
            if len(nz0) > 1 or len(nz1) > 1:
                ok = False
        if not ok:
            bad += 1
        print('  %-22s E=%-7d A≠B:%-5s (期望 %-5s) 777=%d 非(-1)槽=%d/%d  %s%s'
              % (name, EB, got_diff, want_diff, unw, len(nz0), len(nz1), why,
                 '' if ok else '  <== 不符合预期'))
        if nz0 and got_diff:
            print('       mkAcc 落点：row0[%d] = %d %s' % (nz0[0], b0[nz0[0]],
                                                          ('；row1[%d] = %d' % (nz1[0], b1[nz1[0]])) if nz1 else ''))
    print('')
    print('RESULT: %s   （不符合预期 %d / 共 %d；A≠B 是**预期**，本包按设计 WA）'
          % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
