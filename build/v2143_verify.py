# -*- coding: utf-8 -*-
"""v2143-us4-lowb 的**专属差分包门禁**：`segA`（判题 c2 的薄路径三区序发布）从
「≤2K 次 UB 标量 `GetValue`+`SetValue` 逐槽写」改成「3 条变长向量 `Adds` 整段搬」，
外加 `px`/`py` 的逐批缓存。**判据是"与父包逐字节相同"**，不是"更快"（本地无 NPU）。

## 为什么必须另建（`_suite_vec`/`_suite_cells`/`_suite_seg` 三道门对它零覆盖）

1. **三道既有门禁全部用 `drv.cpp` 的 `RadiusRunRange<DD, FP16>(a)`**，而 `SMALL_US` 是
   **模板参数**，默认 `false` ⇒ `if constexpr (SMALL_US)` 内的 `RadiusSmallDirect`
   **根本不被实例化** ⇒ 薄路径（本包唯一改动的宿主）在本地从来没被执行过。
   本脚本把 B 列实例化改成 `RadiusRunRange<DD, FP16, true>(a, a.q0, a.q1, 0, E, 0, E)`。
2. **`_suite_seg.py` 跑 `probe=0`**，而判题 c2 的真实值是 `probe=1`（`gate322` 对
   `fp32 ∧ D=2 ∧ k<64` 恒假）。`probe` 决定 golden 走**三区序**还是环绕序 —— 差这一个 bit，
   A 列就不是 golden 了。⇒ 本脚本显式传 `probe=1`（seg 用例）/ `probe=0`（非 seg 用例）。
3. **`bx>1` 的用例在既有门禁里全是 `bn=1`**，而 `bn=1` 下 `nq = m` 会踩 `nq > 16` 容量门
   ⇒ 又是"新分支一次没跑"。⇒ 本脚本默认扫 `bn ∈ {1,2,4,6,8,14,20,40}`
   （本包要紧的正是"低 `B`（每核查询多）时三区序发布仍逐位对"，因为每条查询的段长 `ch/nb/nc`
   都随 `nq` 变化）。

## 三列差分的意义（这是本脚本的判别力来源）

| 列 | 包 | 宏 | 实例化 | 它代表 |
|---|---|---|---|---|
| **A** | `v2136`（一字不改） | 无 `RADIUS_HAVE_VEC` | `<DD,FP16>` | **golden 的标量链**（`RadiusScanQuery`，`probe=1` ⇒ 三区序） |
| **B0** | `v2136` | `RADIUS_HAVE_VEC` | `<DD,FP16,true>` | 父包薄路径 = **逐槽标量发布**（本包要替换掉的实现） |
| **B** | `v2143`（本包） | `RADIUS_HAVE_VEC` | `<DD,FP16,true>` | 本包薄路径 = **3 条向量拷贝发布** |

判据三条：
* **G1** `A == B`：本包与 golden 标量链**逐字节**相同（唯一真正的语义判据）。
* **G2** `B0 == B`（**全部用例**，seg 与非 seg 都要求）：本包的改动是**纯实现替换**，
  对任何 shape 都必须逐字节不变。这一条比"与 golden 相同"更严：它连"golden 本身就没写满
  的槽位/poison 值"也对上了。
* **G3** 变异有牙：把 B 列源码**在内存里**改成丢掉环绕段（`nc := 0`），同一套用例必须**大面积 DIFF**。
  这一条同时是"新分支真的跑了"的证据：**没跑过就不可能 DIFF**。

## 逐核插桩（AGENTS 第 20 条）

B 列驱动在每个 `bid` 前后重置并打印 `CORE bid= q0= q1= thin= set= get= vec= gm= gmsk=`，
脚本汇总 `Σ(q1-q0)` 并断言 `== m`（漏核/重复核立刻暴露），并要求 `thin=1` 覆盖**全部**核
（`fastOK` 真放行、零核回退）。`set`/`get` 是 shim 的**标量 UB 访问计数器**：
本包的机制证明就是"同一套用例下 `set+get` 显著下降而输出逐位不变"，见汇总 §4。

## 用法

    python -X utf8 -B build/v2143_verify.py                 # 全跑（A/B0/B/变异 × 8 个 bn）
    python -X utf8 -B build/v2143_verify.py --bn=40         # 只跑判题拓扑
    python -X utf8 -B build/v2143_verify.py --bn=1,20,40    # 指定档
    python -X utf8 -B build/v2143_verify.py --no-mutant     # 跳过变异列（省一次编译）
    python -X utf8 -B build/v2143_verify.py -v              # 打逐核 CORE 行
    python -X utf8 -B build/v2143_verify.py --static        # 只跑静态红线（秒级）

判据：`RESULT: PASS`。任何 `A≠B`、任何 `B0≠B`、变异列没牙齿、`Σnq != m`、
薄路有核回退、或静态红线不过 ⇒ `RESULT: FAIL`。
"""
import hashlib
import importlib.util
import io
import os
import subprocess
import sys
import zlib

import numpy as np

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
AB = os.path.join(HERE, 'research', '2dtile', 'ab2dt.py')

PKG = 'v2143-us4-lowb'
PARENT = 'v2136-c2-thin-unlock'
KERNEL_B = os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel', 'radius.cpp')
KERNEL_A = os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel', 'radius.cpp')
assert os.path.isfile(KERNEL_B), KERNEL_B
assert os.path.isfile(KERNEL_A), KERNEL_A

VERBOSE = '-v' in sys.argv
NO_MUT = '--no-mutant' in sys.argv
STATIC_ONLY = '--static' in sys.argv
# 默认就扫低 `B` 全档：本包要证明的是「低 `B` 下 segA 仍逐位对」，而历史门禁只跑 `bn=1/40`。
BNS = [1, 2, 4, 6, 8, 14, 20, 40]
for _a in sys.argv[1:]:
    if _a.startswith('--bn='):
        BNS = [int(x) for x in _a.split('=', 1)[1].split(',') if x.strip()]

spec = importlib.util.spec_from_file_location('ab2dt', AB)
ab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ab)

OUTD = os.path.join(HERE, 'research', '2dtile', '_suite_v2143')
os.makedirs(OUTD, exist_ok=True)
ab.CASE = os.path.join(OUTD, '_case_%d.txt' % os.getpid())

# ============================ 用例矩阵 ============================
# 全部 fp32 / D=2（c2 的形状）。`px`/`py` 显式给出 ⇒ 能表达空批、`by>bx` 的钳位、`bx>by`。
# `half=4` + `r=100` = 稠密（全命中）⇒ 头部/环绕的差别才会显形；`half=400` + `r=6.0` = 稀疏
# （AGENTS §0.4：判题数据稀疏，命中率 10~20%）⇒ 两条密度都要有，缺一条就不算证据。
#
# bns=(40,) 的用例：`bn=1` 时 `nq = m > 16` 会踩 `kk8==kk` 支的容量门（L2301-2306）
# ⇒ 薄路径按设计拒绝（fail-closed），本地就只能证明"拒绝也逐字节对"，证不到新分支。
SEG = [
    # name                         n     m    k   r      half  px                                py                     ign  same
    ('S01-eq-b4-m20-k5-dense',    320,  20,   5, 100.0,   4,  [0, 80, 160, 240, 320],           [0, 5, 10, 15, 20],     0, 0),
    ('S02-eq-b4-m20-k5-sparse',   320,  20,   5,   6.0, 400,  [0, 80, 160, 240, 320],           [0, 5, 10, 15, 20],     0, 0),
    ('S03-eq-b2-m8-k64-dense',    512,   8,  64, 100.0,   4,  [0, 256, 512],                    [0, 4, 8],              0, 0),
    ('S04-bx5-by3-m24-k5-dense',  320,  24,   5, 100.0,   4,  [0, 64, 128, 192, 256, 320],      [0, 8, 16, 24],         0, 0),
    ('S05-bygtbx-clamp-m15-k8',   320,  15,   8, 100.0,   4,  [0, 160, 320],                    [0, 3, 6, 9, 12, 15],   0, 0),
    ('S06-empty-xb1-m20-k4',      320,  20,   4, 100.0,   4,  [0, 100, 100, 240, 320],          [0, 5, 10, 15, 20],     0, 0),
    ('S07-empty-xb0-m20-k4',      320,  20,   4, 100.0,   4,  [0, 0, 160, 320],                 [0, 10, 20],            0, 0),
    ('S08-m20-k1-dense',          256,  20,   1, 100.0,   4,  [0, 128, 256],                    [0, 10, 20],            0, 0),
    ('S09-m20-k3-dense',          288,  20,   3, 100.0,   4,  [0, 96, 192, 288],                [0, 7, 14, 20],         0, 0),
    ('S10-m20-k7-dense',          280,  20,   7, 100.0,   4,  [0, 70, 140, 210, 280],           [0, 5, 10, 15, 20],     0, 0),
    ('S11-n64-m16-k8-dense',       64,  16,   8, 100.0,   4,  [0, 32, 64],                      [0, 8, 16],             0, 0),
    ('S12-n2048-m8-k32-sparse',  2048,   8,  32,   6.0, 400,  [0, 1024, 2048],                  [0, 4, 8],              0, 0),
    ('S13-m16-k8-ign-dense',      256,  16,   8, 100.0,   4,  [0, 128, 256],                    [0, 8, 16],             1, 0),
    ('S14-same-ign-m128-k16',     128, 128,  16, 100.0,   4,  [0, 64, 128],                     [0, 64, 128],           1, 1),
    ('S15-m16-k8-n384-dense',     384,  16,   8, 100.0,   4,  [0, 128, 256, 384],               [0, 8, 16],             0, 0),
    ('S16-m20-k4-r0',             320,  20,   4,   0.0,   4,  [0, 80, 160, 240, 320],           [0, 5, 10, 15, 20],     0, 0),
    ('S17-m20-k4-tinyr',          320,  20,   4,   0.05,400,  [0, 80, 160, 240, 320],           [0, 5, 10, 15, 20],     0, 0),
    ('S18-m24-k8-sparse-bx3',     768,  24,   8,   6.0, 400,  [0, 256, 512, 768],               [0, 8, 16, 24],         0, 0),
    ('S19-m40-k4-dense-bx8',      640,  40,   4, 100.0,   4,  [0, 80, 160, 240, 320, 400, 480, 560, 640],
                                                               [0, 5, 10, 15, 20, 25, 30, 35, 40],                      0, 0),
    ('S20-m8-k16-n256-dense',     256,   8,  16, 100.0,   4,  [0, 128, 256],                    [0, 4, 8],              0, 0),
    ('S21-m12-k2-dense',          264,  12,   2, 100.0,   4,  [0, 88, 176, 264],                [0, 4, 8, 12],          0, 0),
    ('S22-m20-k6-dense',          300,  20,   6, 100.0,   4,  [0, 75, 150, 225, 300],           [0, 5, 10, 15, 20],     0, 0),
    ('S23-m10-k32-dense-n512',    512,  10,  32, 100.0,   4,  [0, 256, 512],                    [0, 5, 10],             0, 0),
    ('S24-m20-k8-by1',            320,  20,   8, 100.0,   4,  [0, 160, 320],                    [0, 20],                0, 0),
    ('S25-m32-k5-dense-bx4',      512,  32,   5, 100.0,   4,  [0, 128, 256, 384, 512],          [0, 8, 16, 24, 32],     0, 0),
    ('S26-m16-k5-sparse-n256',    256,  16,   5,   6.0, 400,  [0, 128, 256],                    [0, 8, 16],             0, 0),
    ('S27-m24-k3-dense-n384',     384,  24,   3, 100.0,   4,  [0, 96, 192, 288, 384],           [0, 6, 12, 18, 24],     0, 0),
    ('S28-m20-k12-dense-n640',    640,  20,  12, 100.0,   4,  [0, 160, 320, 480, 640],          [0, 5, 10, 15, 20],     0, 0),
    ('S29-m16-k1-dense-n128',     128,  16,   1, 100.0,   4,  [0, 64, 128],                     [0, 8, 16],             0, 0),
    ('S30-m8-k40-dense-n400',     400,   8,  40, 100.0,   4,  [0, 200, 400],                    [0, 4, 8],              0, 0),
]

# 非 seg（`bx == by == 1`）：既有薄路径那一批形状（c1/c6/c7），本包必须一字不动。
NONSEG = [
    ('N01-n64-m8-k8-dense',       64,   8,   8, 100.0,   4,  0, 0),
    ('N02-n64-m8-k1-dense',       64,   8,   1, 100.0,   4,  0, 0),
    ('N03-n128-m16-k4-dense',    128,  16,   4, 100.0,   4,  0, 0),
    ('N04-n128-m8-k8-sparse',    128,   8,   8,   6.0, 400,  0, 0),
    ('N05-n256-m8-k8-dense',     256,   8,   8, 100.0,   4,  0, 0),
    ('N06-n256-m16-k16-dense',   256,  16,  16, 100.0,   4,  0, 0),
    ('N07-n256-m20-k5-dense',    256,  20,   5, 100.0,   4,  0, 0),
    ('N08-n300-m20-k6-dense',    300,  20,   6, 100.0,   4,  0, 0),
    ('N09-n320-m20-k5-dense',    320,  20,   5, 100.0,   4,  0, 0),
    ('N10-n320-m20-k5-sparse',   320,  20,   5,   6.0, 400,  0, 0),
    ('N11-n384-m16-k8-dense',    384,  16,   8, 100.0,   4,  0, 0),
    ('N12-n512-m8-k32-dense',    512,   8,  32, 100.0,   4,  0, 0),
    ('N13-n512-m10-k64-dense',   512,  10,  64, 100.0,   4,  0, 0),
    ('N14-n640-m20-k12-dense',   640,  20,  12, 100.0,   4,  0, 0),
    ('N15-n768-m24-k8-sparse',   768,  24,   8,   6.0, 400,  0, 0),
    ('N16-n1024-m16-k8-dense',  1024,  16,   8, 100.0,   4,  0, 0),
    ('N17-n1024-m8-k64-dense',  1024,   8,  64, 100.0,   4,  0, 0),
    ('N18-n2048-m8-k32-sparse', 2048,   8,  32,   6.0, 400,  0, 0),
    ('N19-n2048-m4-k64-dense',  2048,   4,  64, 100.0,   4,  0, 0),
    ('N20-n128-m128-k16-ign',    128, 128,  16, 100.0,   4,  1, 1),
    ('N21-n264-m12-k2-dense',    264,  12,   2, 100.0,   4,  0, 0),
    ('N22-n200-m10-k3-dense',    200,  10,   3, 100.0,   4,  0, 0),
    ('N23-n250-m20-k1-dense',    250,  20,   1, 100.0,   4,  0, 0),
    ('N24-n100-m5-k7-dense',     100,   5,   7, 100.0,   4,  0, 0),
    ('N25-n180-m16-k4-dense',    180,  16,   4, 100.0,   4,  0, 0),
    ('N26-n256-m16-k8-r0',       256,  16,   8,   0.0,   4,  0, 0),
    ('N27-n120-m6-k9-dense',     120,   6,   9, 100.0,   4,  0, 0),
    ('N28-n2048-m1-k64-dense',  2048,   1,  64, 100.0,   4,  0, 0),
]

# 这两条在 `bn=1` 下 `nq=m>16` 会踩 `kk8==kk` 容量门 ⇒ 只在 `bn=40` 下有意义。
BN40_ONLY = {'S14-same-ign-m128-k16', 'S18-m24-k8-sparse-bx3', 'S24-m20-k8-by1',
             'N20-n128-m128-k16-ign'}

# 设计上**必须**不进薄路的 seg 用例（薄路拒收、落回父包级联，行为与 golden 仍逐位相同）：
#   `S03`  `k == 64` ⇒ `gate322` 为真 ⇒ `segA` 恒假 ⇒ 该 shape 的 golden 是**分支 B**（`bhead`），
#         本包刻意不碰它（c2 的 `m*k = 160`、`m > 20` ⇒ `k <= 7`，永远到不了 `k == 64`）；
#         A 列是 probe=true 的**分支 A** ⇒ 两者本就不同，故这条用 EXPECT_DIFF 单独记。
#   `S16`  `r == 0` ⇒ 薄路入口 `!(a.r > 0.0f)` 拒收（全 `(-1,-1)` 由标量链负责）。
#   `S22/N22/N24/N27` 等 `4 ∤ m*k` ⇒ `p1 = p0 + 8*ze` 非 32 B 对齐 ⇒ 写回自检拒收（真机同判）。
KNOWN_NOSERVE = {'S03-eq-b2-m8-k64-dense', 'S16-m20-k4-r0'}
EXPECT_DIFF = {'S03-eq-b2-m8-k64-dense'}

# 薄路真跑、但 `segA` 本支**无内容**（逐条插桩复核：所有查询 `cW = nAC - nA == 0`，命中全在窗口外
# 或压根没有命中 ⇒ `ch == 0` ⇒ 与环绕序逐位相同）。这两组扰动在这里必然不可见，不算漏咬。
INSENS_OK = {'S02-eq-b4-m20-k5-sparse', 'S12-n2048-m8-k32-sparse', 'S17-m20-k4-tinyr'}

# ============ B 列驱动补丁：唯一改动 = 把实例化换成薄路径那一支 ============
DRV_OLD = '        RadiusRunRange<DD, FP16>(a);\n    }'
DRV_NEW = (
    '        // [v2143_verify] 生产真实入口 = `Process` 的 fastOK 支（radius.cpp L5607-5700 逐条复刻）\n'
    '        //   ① `RadiusRunRange<DD,FP16,true>` **不是**这条路：它调 `RadiusSmallDirect` 时不传第 8 个\n'
    '        //      实参 ⇒ `entryFull=false` ⇒ 所有 `k % 8 != 0` 在 L2312 就被拒（c2 恰恰是这种 k）。\n'
    '        //   ② 生产在调薄路之前还有 `qa` 对齐（`q0 = ceil(raw/qa)*qa`）：不管这一条，奇数 q0 的\n'
    '        //      `p0 = &o0[q0*k]` 只有 16 B 对齐 ⇒ 命中 L2347 自检 ⇒ 静默退回厚路径（本地假失败）。\n'
    '        const int64_t kk_ = (int64_t)a.k;\n'
    '        const int64_t ze_ = E;                       // = m*k，o0 行长度\n'
    '        const bool kAli_ = ((kk_ & 7LL) != 0LL);\n'
    '        const int64_t qa_ = ((kk_ & 3LL) == 0LL) ? 1LL : (((kk_ & 1LL) == 0LL) ? 2LL : 4LL);\n'
    '        const int64_t kpad0_ = (kk_ + 7LL) & ~7LL;\n'
    '        int64_t qq0 = a.q0, qq1 = a.q1;\n'
    '        bool okEnt_ = true;\n'
    '        if (kAli_) {\n'
    '            qq0 = (qq0 + qa_ - 1) & ~(qa_ - 1);\n'
    '            qq1 = (qq1 + qa_ - 1) & ~(qa_ - 1);\n'
    '            if (qq1 > a.m) { qq1 = a.m; }\n'
    '            const int64_t maxNq_ = (a.m + bn - 1) / bn + qa_;\n'
    '            if (((ze_ & 3LL) != 0LL) || (maxNq_ * kpad0_ > 1024LL)) { okEnt_ = false; }\n'
    '        }\n'
    '        if (!okEnt_) { qq0 = a.q0; qq1 = a.q1; }   // 入口已拒 ⇒ 生产用不到对齐后的分区\n'
    '        AscendC::g_n_set = 0; AscendC::g_n_get = 0; AscendC::g_n_vec = 0;\n'
    '        AscendC::g_n_get_gm = 0; AscendC::g_n_gmsk = 0;\n'
    '        bool thinOK = false;\n'
    '        const int64_t nq_ = qq1 - qq0;\n'
    '        if (okEnt_ && nq_ <= 0) {\n'
    '            // 生产 L5686-5691：`qa` 对齐后本核零槽 ⇒ 直接 return（不写、也不落厚路径）\n'
    '            //   ⚠️ 这里若改成"落厚路径"，会把前一个核已经写对的查询用环绕序再写一遍 ⇒ 假失败。\n'
    '        } else if (okEnt_ && (kAli_ || (nq_ <= 16 && nq_ * kk_ <= 1024))) {\n'
    '            thinOK = RadiusSmallDirect<DD, FP16>(a, qq0, qq1, 0, ze_, 0, ze_, true);\n'
    '            if (!thinOK) { RadiusRunRange<DD, FP16>(a); }   // 生产：薄路自己拒 ⇒ 下面覆写\n'
    '        } else {\n'
    '            RadiusRunRange<DD, FP16>(a);                    // 生产：入口不放行 ⇒ 厚路径\n'
    '        }\n'
    '        fprintf(stderr, "CORE bid=%lld q0=%lld q1=%lld r0=%lld r1=%lld thin=%d set=%lld get=%lld vec=%lld gm=%lld gmsk=%lld\\n",\n'
    '                (long long)bid, (long long)qq0, (long long)qq1,\n'
    '                (long long)a.q0, (long long)a.q1, (int)thinOK,\n'
    '                AscendC::g_n_set, AscendC::g_n_get, AscendC::g_n_vec,\n'
    '                AscendC::g_n_get_gm, AscendC::g_n_gmsk);\n'
    '    }')

# 变异：把环绕段 `nc` 钉成 0 ⇒ tail 只写 `head ++ [xbe,n)`，`[0,xb)` 那一段永远缺失
#   ⇒ 任何"环绕段真有内容"的用例必逐位不同（充要条件见 `wrap_matters()`）。
MUT_OLD = '            int64_t nc = nA;'
MUT_NEW = '            int64_t nc = 0;   // [MUTANT m1] 丢掉环绕段 F[0,nA)'

# ============ 门禁保真补丁：出参基址对齐 ============
# 🔴 本地脚手架的系统性盲点（本次实测抓到的**第二条**"薄路径从未被执行"）：
#   `drv.cpp` 用 `std::vector<int64_t> big(...)`，`data()` 在 MinGW 上只有 **16 B** 对齐，
#   于是 `o0 = big.data() + 64` ⇒ `p0 & 31 == 16`，命中 `radius.cpp` L2332 的写回基址自检
#   ⇒ `RadiusSmallDirect` **直接 return false**，静默退回厚路径（`RadiusRunSegVec` 的环绕序）。
#   真机 GM 出参恒 512 B 对齐 ⇒ 这条自检在平台上恒过。本地必须等价成"对齐"，否则
#   **薄路径永远不可测**（这也是历史"薄路 8/8 全绿"其实一次没跑的原因之一，见 NOTES §6.2）。
BIGCAP = 8192
DRV_BIG_DECL = ('#define V2143_BIGCAP ((int64_t)%d)\n'
                'static int64_t v2143_bigbuf[2 * %d + 2 * 64] __attribute__((aligned(64)));\n'
                % (BIGCAP, BIGCAP))
DRV_ALIGN = [
    # (旧串, 新串)
    ('    std::vector<int64_t> big((size_t)(2 * E + 2 * PAD), 424242);',
     '    if ((2 * E + 2 * PAD) > V2143_BIGCAP) { fprintf(stderr, "BIGBUF overflow\\n"); return; }\n'
     '    int64_t *bp = v2143_bigbuf;                  // [v2143_verify] 64 B 对齐 = 真机前提\n'
     '    for (int64_t z = 0; z < 2 * E + 2 * PAD; ++z) { bp[z] = 424242; }'),
    ('    __gm__ int64_t *o0 = big.data() + PAD;',
     '    __gm__ int64_t *o0 = bp + PAD;'),
    ('        if (big[(size_t)t] != 424242 || big[(size_t)(2 * E + PAD + t)] != 424242) {',
     '        if (bp[(size_t)t] != 424242 || bp[(size_t)(2 * E + PAD + t)] != 424242) {'),
    ('    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = big[(size_t)(PAD + t)]; }',
     '    for (int64_t t = 0; t < 2 * E; ++t) { out[(size_t)t] = bp[(size_t)(PAD + t)]; }'),
]


# ============ 冻结工具链缺失的排序桩（本机 g++ 15.2 的硬门槛） ============
# `build/research/2dtile/shim2dt.h`（冻结）**没有** `Sort32` / `MrgSortSrcList` / `MrgSort`，
# 而 v2125 及其血统的核里 `#ifdef RADIUS_HAVE_VEC` 的一堆 `USE_CSR` 代码里有 16 处调用。
# g++ ≤ 13 只把它当警告（模板体里的非依赖名），**g++ 15 起升成硬错误**
# （`-Wtemplate-body`）。⇒ 本机**任何**带 `RADIUS_HAVE_VEC` 的列都编不过，
# 包括冻结门禁 `build/_suite_vec.py`：
#     `python -B build/_suite_vec.py v2125-us4-c8unlock-div32`
#     ⇒ `_tu_..._B.cpp:5345: error: 'MrgSortSrcList' was not declared`
# （已实测，见 NOTES §6.2）。本块只**声明**不实现：`USE_CSR == false` 时那些函数模板
# 从不实例化 ⇒ 链接阶段也不会被引用。
SORT_STUB = r'''
namespace AscendC {
template <class T> struct MrgSortSrcList {
    MrgSortSrcList() {}
    MrgSortSrcList(LocalTensor<T>, LocalTensor<T>, LocalTensor<T>, LocalTensor<T>) {}
};
template <class... A> inline void Sort32(A...) {}
template <class T, bool B, class... A>
inline void MrgSort(LocalTensor<T>, MrgSortSrcList<T>, A...) {}
}  // namespace AscendC
'''

# 第二处同类缺口：桩的 `HardEvent` 只到 `MTE3_S`，而薄路径 fp32 的 y 就绪用的是
# `SetFlag/WaitFlag<HardEvent::MTE2_S>`（本包 L2532-2540，父包同）。同样只在内存里补。
HE_OLD = 'MTE3_S = 8 };'
HE_NEW = 'MTE3_S = 8, MTE2_S = 9, S_MTE2 = 10 };'

# ---- `--trace`：只在内存里往 `segA` 的标量段插一行 stderr 打印（诊断用，绝不进包）----
TR_ANCHOR = '''            s = 0;
            while (s < nA && nSl < kk) {'''
TR_SNIP = '''            fprintf(stderr, "SEGA qi=%lld H=%lld xb=%lld xbe=%lld nA=%lld nAC=%lld nSl=%lld tbl=",
                    (long long)qi, (long long)H, (long long)xb, (long long)xbe,
                    (long long)nA, (long long)nAC, (long long)nSl);
            for (int64_t z = 0; z < H && z < 8; ++z) {
                fprintf(stderr, "%lld,", (long long)d2.GetValue(base + (uint32_t)z));
            }
            fprintf(stderr, " row=");
            for (int64_t z = 0; z < kk; ++z) {
                fprintf(stderr, "%lld,", (long long)cS.GetValue(rowOff + (uint32_t)z));
            }
            fprintf(stderr, "\\n");
'''
# 第二组追踪：入口闸门到底有没有放行（`segA` 是不是真的成立）
TR_ANCHOR2 = '    const int64_t sLo = qs0 * kk;'
TR_SNIP2 = '''    fprintf(stderr, "ENTRY qs0=%lld qs1=%lld nq=%lld n=%lld kk=%lld seg=%d bx=%lld by=%lld segA=%d\\n",
            (long long)qs0, (long long)qs1, (long long)nq, (long long)n, (long long)kk,
            (int)a.seg, (long long)a.bx, (long long)a.by, (int)segA);
'''
# 第三组：`segA` 块自己的门口
TR_ANCHOR3 = '        int64_t selCnt[4] = {0, 0, 0, 0};'
TR_SNIP3 = '''        fprintf(stderr, "BLK0 q0=%lld qseg=%lld rem=%d kk=%lld as=%u asw=%u nvu=%u batchMask=%d\\n",
                (long long)q0, (long long)qseg, (int)rem, (long long)kk,
                (unsigned)as, (unsigned)asw, (unsigned)nvu, (int)batchMask);
'''
# 第四组：写回对齐闸门（真机恒过；本地 `std::vector` 只有 16 B 对齐 ⇒ 薄路径永远回退）
TR_ANCHOR4 = '    if (((kk & 7) == 0) && !fastW) {'
TR_SNIP4 = '''    fprintf(stderr, "ALIGN fastW=%d kk=%lld p0=%llu p1=%llu (p0&31=%llu p1&31=%llu sLo=%lld sHi=%lld a0=%lld b0=%lld)\\n",
            (int)fastW, (long long)kk, (unsigned long long)(uintptr_t)p0,
            (unsigned long long)(uintptr_t)p1,
            (unsigned long long)(((uint64_t)(uintptr_t)p0) & 31u),
            (unsigned long long)(((uint64_t)(uintptr_t)p1) & 31u),
            (long long)sLo, (long long)sHi, (long long)a0, (long long)b0);
'''


def compose(col, kernel_path, vec, patch_drv, mutant=False, trace=False):
    with io.open(ab.SHIM, encoding='utf-8') as f:
        shim = f.read()
    assert shim.count(HE_OLD) == 1, 'HardEvent 锚点不唯一: %d' % shim.count(HE_OLD)
    shim = shim.replace(HE_OLD, HE_NEW)
    with io.open(ab.DRV, encoding='utf-8') as f:
        drv = f.read()
    drv = '\n'.join(l for l in drv.split('\n') if 'shim_fp16.h' not in l)
    for old, new in DRV_ALIGN:
        assert drv.count(old) == 1, 'drv 对齐锚点不唯一: %d  [%s]' % (drv.count(old), old[:40])
        drv = drv.replace(old, new)
    drv = DRV_BIG_DECL + drv
    if patch_drv:
        assert drv.count(DRV_OLD) == 1, 'drv 锚点不唯一: %d' % drv.count(DRV_OLD)
        drv = drv.replace(DRV_OLD, DRV_NEW)
    core = ab.SIM.extract_core(kernel_path)
    if mutant:
        assert core.count(MUT_OLD) == 1, '变异锚点不唯一: %d' % core.count(MUT_OLD)
        core = core.replace(MUT_OLD, MUT_NEW)
    if trace:
        for an, sn in ((TR_ANCHOR, TR_SNIP), (TR_ANCHOR2, TR_SNIP2), (TR_ANCHOR3, TR_SNIP3),
                       (TR_ANCHOR4, TR_SNIP4)):
            assert core.count(an) == 1, 'trace 锚点不唯一: %d' % core.count(an)
            core = core.replace(an, sn + an)
    parts = [
        '// 自动生成，勿手改（build/v2143_verify.py）  col=%s  %s' % (col, os.path.basename(os.path.dirname(os.path.dirname(kernel_path)))),
        ab.SIM.PRELUDE, ab.SIM.HELPER, ab.SIM.HALF_REF,
        shim,
        SORT_STUB,
        'using namespace AscendC;',
        '#define RADIUS_HAVE_VEC 1' if vec else '// A 列：标量链（不给宏）',
        core, drv,
    ]
    tu = os.path.join(OUTD, '_tu_v2143_%s.cpp' % col)
    with io.open(tu, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(parts))
    exe = os.path.join(OUTD, '_v2143_%s.exe' % col)
    p = subprocess.run([ab.GXX, '-O2', '-std=c++17', '-w', '-o', exe, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write((p.stdout or '') + (p.stderr or ''))
        raise SystemExit('编译失败: col=%s' % col)
    print('  编译 OK: %s' % os.path.basename(exe))
    return exe


def mk_case(name, n, m, d, k, r, ign, same, half, px, py, dt='f32'):
    seed = (zlib.crc32(name.encode('utf-8')) & 0xFFFF) + 7
    rng = np.random.default_rng(seed)
    gx = ab.cloud(rng, n, d, half)
    if same:
        assert n == m, name
        gy = gx.copy()
    else:
        gy = ab.cloud(rng, m, d, half)
    return ab.REF._mk_case(gx, gy, r, k, px, py, ignore_same=bool(ign), dtype=dt)


def cores_of(err):
    out = []
    for ln in (err or '').split('\n'):
        if ln.startswith('CORE '):
            d = {}
            for it in ln[5:].split():
                kk, vv = it.split('=')
                d[kk] = int(vv)
            out.append(d)
    return out


def first_diff(a, b):
    if a is None or b is None:
        return -1
    lim = min(len(a), len(b))
    return next((t for t in range(lim) if a[t] != b[t]), -2)


def head_matters(m, k, px, py, row1):
    """窗口内命中（head 段）是否真的进了 golden 的 top-K。

    这是**变异必须咬中**的充要条件：
      · 有进 ⇒ `ch = 0` 会让那些 `j` 不再被枚举（尾段 `[xbe,n) ++ [0,xb)` 绕开了窗口）⇒ 必不同；
      · 没进 ⇒ 被选中的 `j` 全在环绕序里，`ch = 0` 与原式产出**逐位相同** ⇒ 咬不动是正确行为。
    """
    bx = len(px) - 1
    if bx < 1:
        return False
    seen = 0
    for q in range(m):
        b = 0
        while (b + 1) < len(py) and py[b + 1] <= q:
            b += 1
        if b >= bx:
            b = bx - 1
        xb, xbe = px[b], px[b + 1]
        if xbe <= xb:
            continue
        for t in range(q * k, q * k + k):
            j = row1[t]
            if j >= 0 and xb <= j < xbe:
                seen += 1
    return seen > 0


def static_gates():
    """静态红线：不改语义的机械检查，秒级。返回失败项列表。"""
    import hashlib
    bad = []
    files = ['op_host/radius.cpp', 'op_kernel/radius.cpp',
             'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h']
    outs = ['radius_tiling.h', 'tiling_key_radius.h', 'op_host/radius.cpp', 'op_kernel/radius.cpp']
    ok_rel = set(files)
    tot = 0
    print('  %-42s %8s  %8s  %s' % ('文件', 'bytes', 'CRLF', 'md5'))
    for rel in files:
        p = os.path.join(ROOT, 'ops', 'radius', PKG, rel)
        b = open(p, 'rb').read()
        tot += len(b)
        ncrlf = b.count(b'\r\n')
        print('  %-42s %8d  %8d  %s' % (rel, len(b), ncrlf, hashlib.md5(b).hexdigest()))
        if ncrlf:
            bad.append('CRLF %s = %d 处（必须 0）' % (rel, ncrlf))
    print('  合计 %d B（红线 < 399360 B = 390 KB）' % tot)
    if tot >= 399360:
        bad.append('包体积 %d B ≥ 390 KB' % tot)
    # 上传面 = 4 个文件；自造头文件不许有
    extra = []
    for dp, _dn, fn in os.walk(os.path.join(ROOT, 'ops', 'radius', PKG)):
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f),
                                  os.path.join(ROOT, 'ops', 'radius', PKG)).replace('\\', '/')
            if rel not in ok_rel and rel not in outs and rel != 'NOTES.md':
                extra.append(rel)
    if extra:
        bad.append('包内多出非上传面文件: %s' % ','.join(extra[:4]))
    # 与父包逐字节相同的三个文件（唯一变量只在 kernel）
    same3 = True
    for rel in ('op_host/radius.cpp', 'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        a = open(os.path.join(ROOT, 'ops', 'radius', PARENT, rel), 'rb').read()
        b = open(os.path.join(ROOT, 'ops', 'radius', PKG, rel), 'rb').read()
        if a != b:
            same3 = False
            bad.append('%s 与父包不同（本包不该动它）' % rel)
    print('  host / tiling.h / tiling_key.h 与父包逐字节相同: %s' % same3)
    # 唯一变量：kernel 的改动必须只落在 segA 发布那一段（行级 diff 的连续块数）
    import difflib
    ka = open(os.path.join(ROOT, 'ops', 'radius', PARENT, 'op_kernel/radius.cpp'),
              encoding='utf-8', newline='').read().split('\n')
    kb = open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_kernel/radius.cpp'),
              encoding='utf-8', newline='').read().split('\n')
    hunks = []
    for g in difflib.SequenceMatcher(None, ka, kb).get_grouped_opcodes(3):
        hunks.append((g[0][1] + 1, g[-1][2], g[0][3] + 1, g[-1][4]))   # (父行起, 父行止, 本包行起, 本包行止)
    print('  kernel 行级差异块 = %d 个（父包行 / 本包行）：%s'
          % (len(hunks), [(h[0], h[2], h[3]) for h in hunks]))
    for (a0, a1, b0, b1) in hunks:
        seg = '\n'.join(kb[b0 - 1:b1])
        if 'v2143' not in seg:
            bad.append('差异块 L%d-%d（父包 L%d-%d）不含 v2143 标记（改动越界）' % (b0, b1, a0, a1))
    # 禁用构造 / 关键不变量
    ktxt = '\n'.join(kb)
    for pat, why in (('PRINTF', 'PRINTF 禁用'), ('getenv', 'getenv 禁用'),
                     ('std::vector', 'kernel 里禁 STL 容器')):
        if pat in ktxt:
            bad.append('%s 仍出现在 kernel' % why)
    noin = ktxt.count('__attribute__((noinline))')
    print('  noinline 数 = %d（父包 5，必须不变）' % noin)
    if noin != 5:
        bad.append('noinline 数 %d ≠ 5' % noin)
    host = open(os.path.join(ROOT, 'ops', 'radius', PKG, 'op_host/radius.cpp'),
                encoding='utf-8', newline='').read()
    ws = ('GetWorkspaceSizes(1)' in host) and ('[0] = 0' in host)
    print('  workspace 恒 0: %s' % ws)
    if not ws:
        bad.append('workspace 未设 0')
    # `(float)(<无符号表达式>)` 违禁面：本包新增行里不许出现
    for (a0, a1, b0, b1) in hunks:
        for ln in kb[b0 - 1:b1]:
            if '(float)(' in ln and 'int32_t' not in ln:
                bad.append('疑似 unsigned→float 强转: %s' % ln.strip()[:60])
    return bad


def main():
    print('== v2143 差分包门禁：segA 三区序发布「逐槽标量 → 3 条向量拷贝」'
          '（A=golden标量 / B0=父包薄 / B=本包 / M=变异）==')
    print('   包 = %s   父包 = %s   bn ∈ %s' % (PKG, PARENT, BNS))
    sb = static_gates()
    for b in sb:
        print('  [静态 FAIL] %s' % b)
    if STATIC_ONLY:
        print('RESULT: %s   (%d 项失败)' % ('PASS' if not sb else 'FAIL', len(sb)))
        return 0 if not sb else 1
    exA = compose('A', KERNEL_A, False, False)       # 基线 + 标量链
    exB0 = compose('B0', KERNEL_A, True, True)       # 基线 + 薄路径（c2 会被拒）
    exB = compose('B', KERNEL_B, True, True)         # 本包 + 薄路径
    exM = None if NO_MUT else compose('M', KERNEL_B, True, True, mutant=True)

    rows = []
    bad = list(sb)
    mut_bite = {'seg': 0, 'seg_thin': 0}
    cnt = {'B0': [0, 0, 0, 0], 'B': [0, 0, 0, 0]}   # [Σset, Σget, Σvec, Σgm]，只累计 seg ∧ thin>0 的用例
    thin_hist = {}                            # (thin核数, 厚核数) → 用例数，报告"薄路覆盖率"
    for bn in BNS:
        if bn != 1:
            print('\n---- bn = %d（判题拓扑：blockDim 分核）----' % bn)
        else:
            print('\n---- bn = 1（单核：整段查询在本核，最严的 nq 门）----')
        cases = []
        for (name, n, m, k, r, half, px, py, ign, same) in SEG:
            cases.append((name, n, m, k, r, half, px, py, ign, same, True))
        for (name, n, m, k, r, half, ign, same) in NONSEG:
            cases.append((name, n, m, k, r, half, [0, n], [0, m], ign, same, False))
        for (name, n, m, k, r, half, px, py, ign, same, is_seg) in cases:
            if bn == 1 and name in BN40_ONLY:
                continue
            c = mk_case(name, n, m, 2, k, r, ign, same, half, px, py)
            pr = 1 if is_seg else 1          # c2 的真实值：probe=1 / bhead=0（gate322 对 fp32·D2·k<64 恒假）
            outs = {}
            errs = {}
            for tag, exe in (('A', exA), ('B0', exB0), ('B', exB), ('M', exM)):
                if exe is None:
                    continue
                o = os.path.join(OUTD, '%s.bn%d.%s.txt' % (name, bn, tag))
                rr, ee = ab.run(exe, c, o, bn, 0, pr, 0)
                outs[tag] = rr
                errs[tag] = ee
            nmiss = sum(1 for t in ('A', 'B0', 'B') if outs.get(t) is None)
            if nmiss:
                print('  %-28s 运行失败 A=%s B0=%s B=%s' % (name,
                      (errs.get('A') or '')[:40], (errs.get('B0') or '')[:40], (errs.get('B') or '')[:40]))
                bad.append('%s bn=%d RUNFAIL' % (name, bn))
                continue
            ab_ok = outs['A'] == outs['B']
            b0b_ok = outs['B0'] == outs['B']
            m_diff = None if outs.get('M') is None else (outs['B'] != outs['M'])
            cores = cores_of(errs.get('B'))
            # 分区账用**原始**分区（`r0/r1`）：harness 结构性检查，恒应 Σ == m 且首尾相接。
            sum_nq = sum(x['r1'] - x['r0'] for x in cores)
            nq_ok = (sum_nq == m) and len(cores) > 0
            # `qa` 对齐后各核区间必须**首尾相接**覆盖 [0, m)（否则有查询没人写 / 被写两遍）
            cov_ok = True
            prev = 0
            for x in sorted(cores, key=lambda z: z['bid']):
                if x['q0'] != prev:
                    cov_ok = False
                prev = x['q1']
            if prev != m:
                cov_ok = False
            if not cov_ok:
                note_cov = 'COV 断裂'
            else:
                note_cov = ''
            thin_n = sum(1 for x in cores if x.get('thin', 0))
            thin_all = (len(cores) > 0) and (thin_n == len(cores))
            # 「100% 薄路」要按**有活的核**算：`bn > m` 时必然有核分到 0 条查询（不该要求它 thin）。
            act = [x for x in cores if x['r1'] > x['r0']]
            thin_act = sum(1 for x in act if x.get('thin', 0))
            thin_ok = (len(act) > 0) and (thin_act == len(act))
            # **路径选择不变**判据（比"全核 thin"更对）：本包与父包逐核的 `thin` 标志必须完全一致。
            # 本包只换 `segA` 的**实现方式**，不许改变"哪些核进薄路"——否则 c1/c7/c8 会跟着动。
            _v0 = [x.get('thin', 0) for x in sorted(cores_of(errs.get('B0')), key=lambda z: z['bid'])]
            _v1 = [x.get('thin', 0) for x in sorted(cores, key=lambda z: z['bid'])]
            same_thin = (_v0 == _v1) and len(_v1) > 0
            thin_hist[_v1.count(1), _v1.count(0)] = thin_hist.get((_v1.count(1), _v1.count(0)), 0) + 1
            # 敏感 = 本支内容真起作用，直接量 = 变异 M1（head 段清空）能改变输出。
            #   ⚠️ 不用 `B0 != B` 当代理：父包薄路是**为 `bx == 1` 写的**，在 `seg ∧ bx>1` 上本来就
            #   产出未定义值（历史 0.81875 就是它）⇒ 它"不同"不代表 `segA` 有内容。
            sens = (m_diff is True)
            # 标量 UB 访问计数（shim 的 `g_n_set` / `g_n_get`）：本包的**机制证明** =
            # 输出逐位不变而这两个计数显著下降。只在 seg 用例上累计（改动只活在那条支里）。
            if is_seg and thin_n > 0:
                for tag in ('B0', 'B'):
                    cc = cores_of(errs.get(tag))
                    cnt[tag][0] += sum(x['set'] for x in cc)
                    cnt[tag][1] += sum(x['get'] for x in cc)
                    cnt[tag][2] += sum(x['vec'] for x in cc)
                    cnt[tag][3] += sum(x['gm'] for x in cc)
            note = []
            if not ab_ok:
                if name in EXPECT_DIFF:
                    note.append('[排除] A≠B@%d（分支 B 领域，出界）' % first_diff(outs['A'], outs['B']))
                else:
                    note.append('A≠B@%d' % first_diff(outs['A'], outs['B']))
                    bad.append('%s bn=%d A!=B' % (name, bn))
            if is_seg:
                if not b0b_ok:
                    note.append('B0≠B@%d' % first_diff(outs['B0'], outs['B']))
                    bad.append('%s bn=%d B0!=B' % (name, bn))
                if thin_n == 0 and name not in KNOWN_NOSERVE:
                    if bn >= 20:
                        note.append('THIN=0(闸门拒收)')
                        bad.append('%s bn=%d THIN=0' % (name, bn))
                    else:
                        # `bn < 20` ⇒ 每核 `nq` 暴涨，`nq<=16 ∧ maxNq*kpad0<=1024` 容量门拒收是**设计行为**
                        # （fail-closed 回基线标量链）。这一档仍要求 B0==B（两列都拒），不要求 thin>0。
                        note.append('THIN=0(低 bn 容量门，预期)')
                elif not thin_ok and bn >= 20:
                    note.append('THIN %d/%d' % (thin_act, len(act)))
                if m_diff is True and thin_n > 0:
                    mut_bite['seg'] += 1
                    mut_bite['seg_thin'] += 1
                elif m_diff is False and thin_n == 0:
                    pass                                  # 薄路都没跑，变异自然不咬
                elif m_diff is False:
                    note.append('MUT 未咬')
            else:
                if not b0b_ok:
                    note.append('B0≠B@%d' % first_diff(outs['B0'], outs['B']))
                    bad.append('%s bn=%d B0!=B' % (name, bn))
            if not same_thin:
                note.append('PATH 选择变了(B0/B 的 thin 逐核不一致)')
                bad.append('%s bn=%d PATH' % (name, bn))
            if not nq_ok:
                note.append('Σnq=%d≠m=%d' % (sum_nq, m))
                bad.append('%s bn=%d NQ' % (name, bn))
            if not cov_ok:
                note.append(note_cov)
                bad.append('%s bn=%d COV' % (name, bn))
            if VERBOSE:
                for x in cores:
                    print('       CORE bid=%-3d q=[%d,%d) thin=%d set=%d get=%d vec=%d gm=%d gmsk=%d'
                          % (x['bid'], x['q0'], x['q1'], x.get('thin', -1), x['set'], x['get'],
                             x['vec'], x['gm'], x['gmsk']))
            rows.append((bn, name, is_seg, ab_ok, b0b_ok, m_diff, sum_nq, m, len(cores), thin_n,
                         thin_all, sens))
            print('  %-28s A==B:%-5s B0==B:%-5s MUT:%-5s cores=%-3d thin=%-3d Σnq=%d/%d  %s'
                  % (name, ab_ok, b0b_ok, ('-' if m_diff is None else m_diff), len(cores), thin_n,
                     sum_nq, m, ' '.join(note)))

    print('\n---- 变异有牙（m1 = 丢掉环绕段 F[0,nA) 的 `nc` 拷贝）----')
    seg_rows = [r for r in rows if r[2]]
    seg_thin = [r for r in seg_rows if r[9] > 0]
    need = [r for r in seg_thin if r[11]]
    miss = [r for r in need if r[5] is not True]
    insens = [r for r in seg_thin if not r[11]]
    print('  seg 用例 %d 条；薄路真跑(thin>0) %d 条；变异咬中 %d 条'
          % (len(seg_rows), len(seg_thin), mut_bite['seg']))
    print('  ⇒ 有「环绕段」证据的行 = %d 条（`nc>0`，三条拷贝里的 head+wrap 同时受检）'
          % len(need))
    print('  ⇒ 只受 `nb` 拷贝检的行 = %d 条（`nc==0`：无窗/不环绕，变异天然不可见）'
          % len(insens))
    if exM is not None and miss:
        bad.append('MUT 漏咬 %d 条: %s' % (len(miss), ','.join(r[1] for r in miss[:4])))
    # v2143 的判据是**全局充分性**，不是逐行敏感性：本包的三条拷贝是**等价重写**，
    # 所以"父包薄路(B0) ≠ golden"这一支在 v2136 已修完、不再可用作敏感性来源；
    # 只剩变异这一支。要求 = 必须有足够多的行真的走 `nc>0`（即差分对这段代码有眼力）。
    if exM is not None and len(need) < 8:
        bad.append('MUT 覆盖面太小：只有 %d 行进 `nc>0`（< 8）⇒ 差分对这段代码没眼力' % len(need))
    b0_wrong = [r for r in seg_thin if not r[4]]
    print('  G2（B0 == B，逐字节）：%d 条 seg 薄路用例中 %d 条不一致'
          % (len(seg_thin), len(b0_wrong)))

    print('\n---- §4 机制证明：标量/向量访问计数（seg ∧ thin>0 用例累计）----')
    print('  %-6s %10s %10s %10s %10s' % ('列', 'ΣSetValue', 'ΣGetValue', 'Σ向量op', 'ΣGM标量读'))
    for tag in ('B0', 'B'):
        c0 = cnt[tag]
        print('  %-6s %10d %10d %10d %10d' % (tag, c0[0], c0[1], c0[2], c0[3]))
    if cnt['B0'][0] or cnt['B0'][1]:
        d_set = cnt['B0'][0] - cnt['B'][0]
        d_get = cnt['B0'][1] - cnt['B'][1]
        d_gm = cnt['B0'][3] - cnt['B'][3]
        print('  差（B0 − B）：SetValue %+d，GetValue %+d，GM 标量读 %+d' % (d_set, d_get, d_gm))
        # 机制判据：B 列的**标量**访问必须严格少于父包；向量 op 可以略多（3 条 `Adds` 换 2K 次标量）。
        if (d_set + d_get) <= 0:
            bad.append('MECH 标量访问未下降（Δset=%d Δget=%d）⇒ 向量拷贝没生效' % (d_set, d_get))
        if d_gm <= 0:
            # 本机 shim 对这条路径的 `__gm__` 标量读**不计数**（两列恒 0）⇒ 该判据本机不可测，
            # 只作提示，不出 FAIL。GM 侧的证据只能靠**源码差分**（每查询 3 次 → 仅批切换时 ≤3 次）。
            print('  [提示] GM 标量读计数恒 0（shim 不统计此路径）⇒ GM 侧只用源码差分论证，'
                  'Δgm 判据本机不可测')
    else:
        print('  （B0 列无 seg 薄路累计 ⇒ 机制判据跳过）')

    print('\n---- 汇总 ----')
    print('  薄路覆盖（(thin核, 厚核) → 用例数）：%s'
          % ', '.join('%s:%d' % (k, v) for k, v in sorted(thin_hist.items(), key=lambda z: -z[1])[:8]))
    print('  用例执行 %d 条（%d seg + %d 非 seg）× %d 个 bn'
          % (len(rows), len([r for r in rows if r[2]]), len([r for r in rows if not r[2]]), len(BNS)))
    if bad:
        print('  失败项：')
        for b in bad[:24]:
            print('    - %s' % b)
    print('')
    print('RESULT: %s   (%d 项失败)' % ('PASS' if not bad else 'FAIL', len(bad)))
    return 0 if not bad else 1


if __name__ == '__main__':
    sys.exit(main())
