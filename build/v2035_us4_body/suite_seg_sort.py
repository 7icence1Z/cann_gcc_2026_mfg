# -*- coding: utf-8 -*-
"""多批（seg，`bx>1` / `by>1`）回归套件——**给「seg 路向量化」补的那道本地门禁**。

## 为什么要单开一个套件（这是本脚本存在的唯一理由）

`python -B build\\_suite_vec.py` 的用例矩阵第 79 行自己写着：
    「用例矩阵：全部 bx=by=1（非多批）⇒ 向量臂的进入门 `(!seg || bx==1) && n>=256` 会打开」
⇒ **现存的四道本地门禁（`_golden_cmp` / `_suite_cells` / `_suite_vec` / `_prefire_check`）
   里没有一条 `bx>1` 的用例**，而判题机上 **c4 / c6 两格恰恰是多批**（FACTS §3：c4 `bx>1`、c6 `bx>1`，
   两格合计离 `tbest` 6.4× / 9.8×，是八格里最烂的两格）。
⇒ 结论：**今天任何人改 `RadiusRunRange` 的 seg 分支（L1821–L1893）或 `RadiusScanQuery`，
   四道门禁都会照绿放行——那是最危险的一种"全绿"。** 本套件就是补这个洞。

## 它现在的状态（必须写清楚，别自欺）

`RadiusRunRange` 现在的 seg 分支是逐查询标量链（L1836–L1893），**A 列（不定义 `RADIUS_HAVE_VEC`）
与 B 列（定义）在 seg 用例上走的是同一份代码** ⇒ **今天跑本套件必 PASS，而且它是同义反复**，
不构成任何证据。它的价值是**前瞻的**：
  ① 把 seg 的参考输出钉成逐字节基准（今后 seg 一旦向量化，A==B 就是硬证据）；
  ② 现在就能验证 ptr 管线（`px`/`py`/越界钳末批/空批）在 shim + `drv.cpp` 上通得过去
     （`drv.cpp` L81 `a.seg = (a.bx>1)||(a.by>1)`，`bx`/`by` 从用例文件读，已核）；
  ③ `bn>1` 的用例让**一个核的查询区间横跨批边界**——任何"每核只服务一个批"的实现都会被它抓住。

## 用例矩阵（专挑「向量化 seg 最容易写错」的地方）

* `px`/`py` 显式给出（不走 `ab.case_of` 的等分），所以能表达：空批、`by>bx` 的越界钳末批、`bx>by`。
* `dense`（`half=4`）是**关键**：只有稠密时「旋转起点 `px[b]`」才会真正改变 first-K 的顺序
  （标量链 L225 `j = xb` + L230–L280 两段：`[xb,n)` 然后 `[0,xb)`）。稀疏用例下后缀就够 k 个命中，
  **".仅扫后缀"的错实现也能全绿** ⇒ 稀疏用例必须配稠密用例才有判别力。
* `same=True` + `ign=True`：`j == i` 是**全局号**（题面 L279 钉死，v202 实现），旋转后仍必须成立。

## 用法

    python -B build\\_suite_seg.py [包名，默认 v870-slim-mech] [-v]
    python -B build\\_suite_seg.py <包名> --mutant=m1   # 变异检验：证明本套件"有牙"

判据：`RESULT: PASS`（所有用例 A 列与 B 列落盘逐字节相同）。

## `--mutant`：套件自己的"牙齿检验"（在一个门禁上做变异测试）

只改 **B 列**那份源码文本（内存里 replace，**不落盘、不动任何既有文件**），A 列保持原样：

| 变异 | 改什么 | 期望 |
|---|---|---|
| `m1` | 标量链 L232 `p1end = bhead ? n : xb` → `0`（等于**砍掉环绕回扫** `[0,xb)`） | 稠密用例必须 DIFF |
| `m2` | L1856 `xb = a.px[b]` → `0`（等于**丢掉旋转起点**，退化成升序全量扫） | 只有稠密用例 DIFF；稀疏用例可能仍全绿 ⇒ 这正是"稀疏用例没判别力"的实证 |

`--mutant` 的目的不是证明包对，而是证明**这套用例真的能抓住 seg 语义写错**；
抓不住就说明用例选错了，得先修用例，别急着改内核。
"""
import importlib.util
import io
import os
import sys
import zlib

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

argv = [a for a in sys.argv[1:] if not a.startswith('-')]
VERBOSE = '-v' in sys.argv
MUTANT = ''
for _a in sys.argv[1:]:
    if _a.startswith('--mutant='):
        MUTANT = _a.split('=', 1)[1]
PKG = argv[0] if argv else 'v870-slim-mech'
KERNEL = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL), KERNEL

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'v2035_us4_body', '_segout')
os.makedirs(OUTD, exist_ok=True)
# 同 _suite_vec：ab2dt 的用例文件是单一共享路径，并行跑会串味 ⇒ 按 PID 分文件
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())


# ===== 排序族桩（**本地仿真专用**；判题机用真 CANN 头文件，本桩不上传）=====
_S32 = os.path.join(HERE, 'v1997_sort32', 'shim1997.h')
with io.open(_S32, encoding='utf-8') as _f:
    _s32 = _f.read()
_a = _s32.index('// [v1932] 排序族桩')
_b = _s32.index('Cast 三族补充')
_S32_TAIL = '''
    //  [v2035] 六参 `MrgSort` 转发（真头文件形态；本桩上游只有三参 `MrgSort4Info` 版）
    template <typename T, bool isSetMask = true>
    inline void MrgSort(const LocalTensor<T> &dst, const MrgSortSrcList<T> &srcList,
                        const uint16_t elementCountList[4], uint32_t sortedNum[4],
                        uint16_t validBit, uint8_t repeatTimes) {
        MrgSort4Info info;
        for (int k = 0; k < 4; ++k) info.elementLengths[k] = elementCountList[k];
        info.validBit = validBit;
        info.repeatTimes = (uint16_t)repeatTimes;
        info.ifExhaustedSuspension = false;
        MrgSort<T>(dst, srcList, info);
        for (int k = 0; k < 4; ++k) sortedNum[k] = (uint32_t)elementCountList[k];
    }
    }
    '''
SORT_SHIM = (
    'namespace AscendC {\n'
    '// [v2035] 本地 shim 缺的 float<-int32 `Cast`（真头文件里有）\n'
    'inline void Cast(LocalTensor<float> dst, const LocalTensor<int32_t> &src, RoundMode, int32_t count) {\n'
    '    for (int32_t i = 0; i < count; ++i) dst.SetValue((uint32_t)i, (float)src.GetValue((uint32_t)i));\n'
    '}\n'
    #  [v2035] `ShimUbOff` 定义在 splice 段**之前**（`shim2dt.h` 完全没有）⇒ 这里补一个惰性版；
    #  `ShimViol`/`g_viol` 在 splice 段**之内**，不重复定义。
    'template <typename T> inline long long ShimUbOff(const LocalTensor<T> &) { return 0LL; }\n'
    + _s32[_a:_b].replace('static ', 'static thread_local ') + _S32_TAIL
)


def compose(vec, tag):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read() + SORT_SHIM
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    core = ab.SIM.extract_core(KERNEL)
    if MUTANT and vec:
        old, new = MUT[MUTANT]
        assert core.count(old) == 1, ('变异锚点不唯一/不存在: %r x%d' % (old, core.count(old)))
        core = core.replace(old, new)
        print('  [mutant %s] 只变异 B 列：%r -> %r' % (MUTANT, old, new))
    parts = [
        '// 自动生成，勿手改（build/_suite_seg.py）  %s  %s' % (PKG, tag),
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
    s = ab.subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    if s.returncode != 0:
        sys.stderr.write((s.stdout or '') + (s.stderr or ''))
        raise SystemExit('编译失败: %s %s' % (PKG, tag))
    print('  编译 OK: %s_%s.exe' % (PKG, tag))
    return exe


# 变异表：锚点必须逐字出现在 v870 血统的内核源码里（断言 count==1）
MUT = {
    'm1': ('const int64_t p1end = bhead ? n : xb;',
           'const int64_t p1end = 0;'),
    'm2': ('if (b < a.bx) {\n                xb = a.px[b];',
           'if (b < a.bx) {\n                xb = 0;'),
    # [v940] 以下三条只对「seg 已向量化」的血统（v940+）有意义：证旋转/毒头/批归属任一处写错都会被抓。
    'm3': ('ax.head = rb - ax.n0;',
           'ax.head = 0;'),
    'm4': ('if (rot == 0 && a.head > 0 && nbase == lo) {',
           'if (false) {'),
    'm5': ('ax.n0   = rb & ~msk;\n        ax.head = rb - ax.n0;',
           'ax.n0   = 0;\n        ax.head = 0;'),
}

# name, n, m, d, k, r, dtype, ign, half, px, py, bn
#   px/py 必须满足 ptr[0]=0、ptr[-1]==n/m（题面 L267/L268 钉死端点）
CASES = [
    # ---- c4 同形状（n≈20480, m≈28, D2, fp32, k>=64, bx>1）——判题 c4 是 seg 标量链 ----
    ('c4like-b2-n20480-k64', 20480, 28, 2, 64, 6.0, 'f32', False, 400,
     [0, 10240, 20480], [0, 14, 28], 1),
    # 同一形状但 3 个虚拟核 ⇒ 至少两个核的查询区间横跨批边界（14/28 与 9/19/28 的交错）
    ('c4like-b2-n20480-k64-bn3', 20480, 28, 2, 64, 6.0, 'f32', False, 400,
     [0, 10240, 20480], [0, 14, 28], 3),
    # ---- c6 同形状（n<8192, m≈64, D2, fp32, k<64, bx>1）----
    ('c6like-b2-n8192-k56', 8192, 64, 2, 56, 6.0, 'f32', False, 400,
     [0, 4096, 8192], [0, 32, 64], 2),
    # ---- 稠密：只有这里"旋转起点"才真的改 first-K 顺序（判 c4/c6 稀疏，但门禁要稠密）----
    ('dense-b2-n1025-k8', 1025, 33, 2, 8, 2.0, 'f32', False, 4,
     [0, 512, 1025], [0, 17, 33], 1),
    ('dense-b3-n4097-k16', 4097, 65, 3, 16, 2.0, 'f32', False, 4,
     [0, 1024, 2600, 4097], [0, 20, 41, 65], 2),
    ('dense-f16-b2-n1025-k16', 1025, 33, 2, 16, 2.0, 'f16', False, 4,
     [0, 512, 1025], [0, 17, 33], 1),
    # ---- same + ign：j==i 是全局号，旋转后仍须剔 ----
    ('ign-same-b2-n2048-k16', 2048, 2048, 2, 16, 6.0, 'f32', True, 400,
     [0, 1024, 2048], [0, 1024, 2048], 1),
    ('ign-same-dense-b3-n1025-k8', 1025, 1025, 3, 8, 2.0, 'f32', True, 4,
     [0, 300, 700, 1025], [0, 300, 700, 1025], 1),
    # ---- by>bx：b>=bx 的查询必须**钳到末批**（v318 判题读数：留空 0.5 / 全量扫 0.5 / 钳末批 1.0）----
    ('clamp-by4-bx2-n4097-k32', 4097, 97, 3, 32, 6.0, 'f32', False, 400,
     [0, 2048, 4097], [0, 25, 48, 73, 97], 1),
    # ---- bx>by：多出来的 x 批谁也扫不到，但旋转起点仍按 py 批号取（不得写成 px[by]）----
    ('bx3-by2-n4097-k8', 4097, 33, 2, 8, 6.0, 'f32', False, 400,
     [0, 900, 2600, 4097], [0, 16, 33], 1),
    # ---- 空批（指针相邻相等）：xb==xbe，旋转起点 px[b]==px[b+1] ----
    ('empty-batch-b3-n4097-k8', 4097, 33, 2, 8, 6.0, 'f32', False, 400,
     [0, 0, 4097, 4097], [0, 16, 33], 1),
    # ---- r=0：整段 (-1,-1)，不给任何"反正没命中"的侥幸 ----
    ('r0-b2-n4097-k8', 4097, 33, 2, 8, 0.0, 'f32', False, 400,
     [0, 2048, 4097], [0, 16, 33], 1),
    # ---- 顶满 K（r=100）：first-K 截断 + 尾槽一个不填，顺序错一个点就 DIFF ----
    ('fullk-b2-n1025-k8', 1025, 1025, 2, 8, 100.0, 'f32', True, 4,
     [0, 512, 1025], [0, 512, 1025], 1),
]


def main():
    print('== seg 套件：%s   (%d 个用例 × 2 列) ==' % (PKG, len(CASES)))
    print('   注意：当前 seg 分支是逐查询标量链 ⇒ A/B 同码，本跑 PASS 属**同义反复**；')
    print('   它的用途是把参考输出钉住，供"seg 向量化"那一发做硬对拍。')
    exA = compose(False, 'A')
    exB = compose(True, 'B')
    bad = 0
    for (name, n, m, d, k, r, dt, ign, half, px, py, bn) in CASES:
        seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
        rng = ab.np.random.default_rng(seed)
        gx = ab.cloud(rng, n, d, half)
        gy = gx.copy() if (ign and n == m) else ab.cloud(rng, m, d, half)
        c = ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=ign, dtype=dt)
        oA = os.path.join(OUTD, '%s.%s.A.txt' % (PKG, name))
        oB = os.path.join(OUTD, '%s.%s.B.txt' % (PKG, name))
        rA, eA = ab.run(exA, c, oA, bn)
        rB, eB = ab.run(exB, c, oB, bn)
        if rA is None or rB is None:
            print('  %-28s 运行失败 A=%s B=%s' % (name, eA, eB))
            bad += 1
            continue
        ok = (rA == rB)
        tag = ''
        if not ok:
            lim = min(len(rA), len(rB))
            p = next((t for t in range(lim) if rA[t] != rB[t]), lim)
            tag = '  首个差异 @ offset %d' % p
            bad += 1
        elif VERBOSE:
            tag = '  字节=%d' % len(rA)
        print('  %-28s A==B: %-5s%s' % (name, ok, tag))
    print('')
    print('RESULT: %s   (%d 个用例不一致 / 共 %d)' % ('PASS' if bad == 0 else 'FAIL', bad, len(CASES)))
    return 0 if bad == 0 else 1


sys.exit(main())
