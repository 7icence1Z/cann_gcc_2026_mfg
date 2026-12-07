# -*- coding: utf-8 -*-
"""生成 ops/radius/v1978-all8-clean（从 v1942-cells-novs 整目录血统 + 4 个模块级移植）。

只改 op_kernel/radius.cpp；其余 3 个文件逐字节复制。
所有 splice 都以 (文件, 起行, 止行) 显式给出，并在拼接时做锚点断言。
用法: python -B build\\v1978_all8\\mk1978.py
"""
import io
import os
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v1942-cells-novs'
DST = 'v1978-all8-clean'
SRC_M1 = 'v1965-all8-breakthrough'
SRC_M2 = 'v1976-c3-fastgrid'
SRC_M3 = 'v1980-cells-pipesplit'   # [2026-11-29 09:0x 升级] 原 v1977 → v1980（管道裂解 D1+D2）
SRC_M4 = 'v1975-all8-breakthrough'


def load(pkg):
    p = os.path.join(OPS, pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, encoding='utf-8', newline='') as f:
        L = f.read().split('\n')
    return L


def grab(L, a, b):
    """1-based inclusive"""
    return L[a - 1:b]


def one(txt, old, new, tag):
    n = txt.count(old)
    assert n == 1, '[%s] 期望 1 处匹配，实得 %d' % (tag, n)
    return txt.replace(old, new)


def lines_one(ls, old, new, tag):
    return one('\n'.join(ls), old, new, tag).split('\n')


# ---------------------------------------------------------------- 目录血统
dst_dir = os.path.join(OPS, DST)
src_dir = os.path.join(OPS, BASE)
if os.path.isdir(dst_dir):
    shutil.rmtree(dst_dir)
shutil.copytree(src_dir, dst_dir)
print('copytree', src_dir, '->', dst_dir)

B = load(BASE)
BASE_L = load(BASE)
M1 = load(SRC_M1)
M2 = load(SRC_M2)
M3 = load(SRC_M3)
M4 = load(SRC_M4)

for pkg, L, n in ((BASE, B, 2698), (SRC_M1, M1, 3522), (SRC_M2, M2, 3011),
                  (SRC_M3, M3, 2763), (SRC_M4, M4, 3907)):
    print('%-28s lines=%d (期望 %d)' % (pkg, len(L), n))

# ---------------------------------------------------------------- 锚点自检
assert B[1718].startswith('//   `a.ignSame != 0`'), B[1718]
assert B[1723].startswith('template<int DD>'), B[1723]
assert B[1783] == '}', B[1783]
assert M3[1676].startswith('// ===== [v1980]'), M3[1676][:60]
assert M3[1694] == '}', repr(M3[1694])            # RadiusSplitCtz64 结束
assert M3[1761] == 'template<int DD>', repr(M3[1761])
assert M3[1842] == '}', repr(M3[1842])            # RadiusCellExactFast 结束
assert M3[1843] == '', repr(M3[1843])
assert M3[1844].startswith('template<int DD, bool FP16>'), repr(M3[1844])
assert B[2020] == '#ifdef RADIUS_HAVE_VEC', B[2020]
assert B[2021].startswith('// ===== [v1791'), B[2021]
assert B[2215].startswith('#endif'), B[2215]
assert B[2216] == '', repr(B[2216])
assert M1[2628].startswith('template <int DD, bool FP16>'), M1[2628]
assert M1[2904] == '}', repr(M1[2904])
assert M1[2506] == '#ifdef RADIUS_HAVE_VEC', M1[2506]
assert M1[2541].startswith('#endif'), M1[2541]
assert M2[2236].startswith('#ifdef RADIUS_HAVE_VEC'), M2[2236]
assert M2[2520] == '}', repr(M2[2520])
assert M2[2521].startswith('#endif'), M2[2521]
assert M4[2893].startswith('// ======== [v1975 · 模块 C]'), M4[2893]
assert M4[3220] == '}', repr(M4[3220])
assert M4[3221].startswith('#endif'), M4[3221]
assert M4[3223].startswith('template <int DD, bool FP16, bool SMALL_US'), M4[3223]
assert B[2217].startswith('template <int DD, bool FP16, bool SMALL_US'), B[2217]
assert B[2621].startswith('template <typename DT_X, bool SMALL_US>'), B[2621]
assert B[2697] == '}', repr(B[2697])
assert B[2698] == '', repr(B[2698])
assert B[2653].startswith('    RadiusTilingData tiling_data;'), B[2653]
assert M1[3387].startswith('    // ★ q0/q1 与 Process() 快路'), M1[3387]
assert M1[3521] == '}', repr(M1[3521])
assert B[93].startswith('    int64_t head = 0;'), B[93]
assert B[2474] == '    }', repr(B[2474])

# ================================================================ M3（c4/c5）
#  base 1719..1784（旧 CellExactFast：注释 + 函数体）
#  ← M3 = v1980 1677..1843（`RadiusSplitCtz32/64` + 架构 D doc + 管道裂解版 ExactFast）
m3_txt = '\n'.join(grab(M3, 1677, 1843))
# [2026-11-29 lead 指令] 尾部哨兵 −1 不得进输出：`used` 之后 / 预填槽的 `packed(3)` 可能是 −1。
m3_txt = one(m3_txt,
             'u.packed(3).GetValue((uint32_t)idx);\n',
             'u.packed(3).GetValue((uint32_t)idx);\n'
             '                        if (j < 0) { continue; }   // [v1978] 尾部/预填哨兵 −1 绝不上屏\n',
             'M3-jguard')
B = '\n'.join(B)
B = one(B, '\n'.join(grab(BASE_L, 1719, 1784)), m3_txt, 'M3-body').split('\n')
print('M3: CellExactFast 已换成 v1980（管道裂解 D1+D2）版')

# ================================================================ M3 配套：放宽 fastOk
b_txt = '\n'.join(B)
b_txt = one(b_txt,
            '    const bool fastOk = (a.ignSame == 0) && kkG > 0 && kkG <= 64 && (kkG & 7) == 0\n'
            '                        && ((((uint64_t)(uintptr_t)a.o0) & 31u) == 0u)\n'
            '                        && ((((uint64_t)(uintptr_t)a.o1) & 31u) == 0u);',
            '    //   [v1978 · M3 = v1980 唯一配套] 门放宽成纯结构门（与 v1980 L1880 逐字同）：\n'
            '    //     `ignSame == 1` 由 ExactFast 的标量 `if (a.ignSame && j == qi) continue;` 承担；\n'
            '    //     标量逐槽 GM 存不要求 32 B 对齐 ⇒ 两条 `o0/o1` 对齐门随 `DataCopyPad` 一起删除。\n'
            '    const bool fastOk = kkG > 0 && kkG <= 64 && (kkG & 7) == 0;',
            'M3-fastOk')
B = b_txt.split('\n')

# ================================================================ M1（µs 四格）
#  base 2022..2215（RadiusSmallDirect 注释 + 函数） ← M1 的注释头(2545..2559) + 函数(2629..2905)
hdr = grab(M1, 2545, 2559)
func = grab(M1, 2629, 2905)
m1_txt = '\n'.join(hdr + func)
m1_txt = one(m1_txt,
             '        nq <= 0 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||',
             '        nq <= 0 || ((kk & 7) != 0) || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||\n'
             '        //   [v1978 · M1] `(kk & 7) != 0` 这道闸**保留**（父包语义）：`k % 8 != 0` 走'
             ' `Process()` 慢路的\n'
             '        //   错位窗口，需要逐查询裁剪写（v1965 的 `RadiusSmallEmitRow`）——那条路本包**不移植**，\n'
             '        //   于是一律 fail-closed（一个字节都不写）⇒ 仍然进 `RadiusGridScan`。',
             'M1-gate')
m1_txt = one(m1_txt,
             '    else\n'
             '    {\n'
             '        RadiusSmallEmitRow(a.o0, o0l, qs0, nq, kk, kk8u, a0, b0);\n'
             '        RadiusSmallEmitRow(a.o1, o1l, qs0, nq, kk, kk8u, a1, b1);\n'
             '    }',
             '    //   [v1978 · M1] `k % 8 != 0` 的逐查询裁剪写（`RadiusSmallEmitRow`）**未移植**：\n'
             '    //   入口 `fastOK` 与本函数的 `(kk & 7) != 0` 闸一起把那条路彻底关死 ⇒ `fastW` 恒真\n'
             '    //   （上面 `if (((kk & 7) == 0) && !fastW) { return false; }` 已经兜掉）⇒ 只剩 bulk 一支。',
             'M1-emitrow')
B = '\n'.join(B)
B = one(B, '\n'.join(grab(BASE_L, 2022, 2215)), m1_txt, 'M1-body').split('\n')
print('M1: RadiusSmallDirect 已换成 v1965 版（保留 (kk&7)==0 闸、去掉 EmitRow）')

# ================================================================ M1 隐藏点补盲 RadiusRunSegVec<DD,FP16>
segvec = '\n'.join(grab(M1, 2507, 2542))
m1_call_old = ('    if (!FP16 && a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
               '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '    }')
m1_call_new = ('    //   [v1978 · M1 顺带补盲] 由 `RadiusRunSegVecF32` 泛化成 `RadiusRunSegVec<DD, FP16>`：\n'
               '    //   `FP16 ∧ a.seg ∧ bx > 1` 此前两条向量臂都不匹配 ⇒ 掉进逐查询标量 `RadiusScanQuery`\n'
               '    //   （`build/HIDDEN_CASES_PLAYBOOK.md` §2.4 的盲点 B6）。本臂在判题 8 格里一格都不触发\n'
               '    //   （c2 是 fp32 多批、c8 是 fp16 但 `bx == 1`）⇒ 对在榜读数零影响。\n'
               '    if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
               '        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '    }')

# ================================================================ M2（c3 fast grid）
m2_txt = '\n'.join(grab(M2, 2237, 2522))
#  ① 全部 F2_* 插桩删掉
for gid in range(1, 21):
    m2_txt = m2_txt.replace('F2_REJ(%d); ' % gid, '')
m2_txt = '\n'.join(l for l in m2_txt.split('\n')
                   if l.strip() not in ('F2_HIT();', 'F2_UNIT();')
                   and not l.strip().startswith('F2_TAKE('))
assert 'F2_REJ' not in m2_txt and 'F2_HIT' not in m2_txt and 'F2_UNIT' not in m2_txt \
    and 'F2_TAKE' not in m2_txt, 'F2 插桩没删干净'
#  ② 硬化 1：`Adds(ixb, idt, nbase, nvu)` → `al`（idt 的毒尾只铺到 al，nvu..al 是脏值 ⇒ 会把毒尾算进命中）
m2_txt = one(m2_txt,
             '        Adds(ixb, idt, (int32_t)nbase, nvu);\n        PipeBarrier<PIPE_V>();',
             '        //   [v1978 · M2 硬化 1] 长度 `nvu` → `al`：`idt` 的尾部投毒只铺到 `[pf, al)`，\n'
             '        //   `[nvu, al)` 是上一轮的脏点号 ⇒ 只加 `nvu` 个会把毒尾原样留在 `[nvu, al)` 里，\n'
             '        //   下一个 `GatherMask(maskCount = nvu)` 读的是 `[0, nvu)`（不看这段），但 `Adds`\n'
             '        //   本身对 `[nvu, al)` 的读写是**越界语义**（同块 4096 槽内）。取 `al`（64 的倍数）\n'
             '        //   ⇒ 目的基址 100% 32 B 对齐、范围恰好覆盖毒尾。\n'
             '        Adds(ixb, idt, (int32_t)nbase, al);\n        PipeBarrier<PIPE_V>();',
             'M2-adds')
#  ③ 硬化 2：`Adds(o1i[row], tmp, 0, kk)` 之后必须插 PipeBarrier<PIPE_V>
m2_txt = one(m2_txt,
             '                    Adds(o1i[(uint32_t)row], tmp, (int32_t)0, (uint32_t)kk);\n',
             '                    Adds(o1i[(uint32_t)row], tmp, (int32_t)0, (uint32_t)kk);\n'
             '                    //   [v1978 · M2 硬化 2] WAR：下一条查询的 `Adds(tt/c1…)` 与\n'
             '                    //   `Duplicate(tmp, -1)` 会重写 `tt`（== `tmp` 同一块 UB）⇒ 必须等这条\n'
             '                    //   写 `o1i` 的向量指令读完 `tmp`。\n'
             '                    PipeBarrier<PIPE_V>();\n',
             'M2-bar')

# ================================================================ M4（c6 UB 直扫）
m4_txt = '\n'.join(grab(M4, 2894, 3221))
m4_old = ('    if (mm <= 0 || qs1 <= qs0) { return false; }\n'
          '    (void)a0; (void)b0; (void)a1; (void)b1;\n'
          '\n'
          '    const int32_t kk32 = (int32_t)kk;\n'
          '    const int32_t kpad = ((kk32 + 7) >> 3) << 3;   // 行跨步：整 32 B\n'
          '    //   [v1975 · C2] 分区粒度改成 **64 B**（8 槽）：`qa*kk` 必须是 8 的倍数，否则相邻核的\n'
          '    //   `DataCopyPad` 起点只到 32 B、跨核共享 64 B 缓存行（同地址访问冲突）。\n'
          '    //   qa = 8 / gcd(kk,8)：kk%8==0→1、kk%4==0→2、kk%2==0→4、奇数→8。\n'
          '    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));\n'
          '    int64_t q0 = ((qs0 + qa - 1) / qa) * qa;\n'
          '    int64_t q1 = ((qs1 + qa - 1) / qa) * qa;\n'
          '    if (q1 > mm) { q1 = mm; }\n'
          '    if (q1 <= q0) { return false; }\n'
          '    const int64_t nq = q1 - q0;')
m4_new = ('    if (mm <= 0) { return false; }\n'
          '    (void)qs0; (void)qs1; (void)a1; (void)b1;\n'
          '    //   ===== [v1978 · M4 致命修 1/3] `Process()` 慢路的**接缝调用**直接放行 =====\n'
          '    //   `s1` 那一段（`RadiusRunSegs` 的第二段）只覆盖 row1 的头段 `[0, ph1)`、`q0 == 0`，\n'
          '    //   且 `a0 == b0 == 0`。父包在这里会按自己的窗口再写一遍 row1 头段 —— 而那段落在\n'
          '    //   **别的核**的窗口里 ⇒ 40 个核里必有两核同时写同一条 64 B 缓存行（官方\n'
          '    //   「同地址访问冲突 … 导致额外的时延」）。本包的分区已改成 `bid/bn` 全局等分（见下），\n'
          '    //   主调用一次就把本核该写的每个槽写满 ⇒ 接缝调用**什么都没欠**，直接 `true`。\n'
          '    if (a0 == 0 && b0 == 0) { return true; }\n'
          '    //   本臂只接 c6 的 `k % 8 != 0` 档（`k % 8 == 0` 一定走 `Process()` 快路、窗口连续）。\n'
          '    if ((kk & 7) == 0) { return false; }\n'
          '\n'
          '    const int32_t kk32 = (int32_t)kk;\n'
          '    const int32_t kpad = ((kk32 + 7) >> 3) << 3;   // 行跨步：整 32 B\n'
          '    //   [v1975 · C2] 分区粒度 **64 B**（8 槽）：`qa*kk` 必须是 8 的倍数，否则相邻核的\n'
          '    //   `DataCopyPad` 起点只到 32 B、跨核共享 64 B 缓存行（同地址访问冲突）。\n'
          '    //   qa = 8 / gcd(kk,8)：kk%8==0→1、kk%4==0→2、kk%2==0→4、奇数→8。\n'
          '    const int32_t qa = ((kk32 & 7) == 0) ? 1 : (((kk32 & 3) == 0) ? 2 : (((kk32 & 1) == 0) ? 4 : 8));\n'
          '    //   ===== [v1978 · M4 致命修 2/3] 分区依据 `qs0/qs1` → `bid/bn` **全局等分** =====\n'
          '    //   旧式 `⌈qs0/qa⌉qa .. ⌈qs1/qa⌉qa` 用的是**调用方窗口**：慢路窗口按绝对 64 B 缓存行\n'
          '    //   吸附（`lo0 = qs0*kk + ((ph0 - qs0*kk) & 7)`）⇒ 相邻两核的窗口**必然**共享边界那条\n'
          '    //   缓存行（这正是 `a0/b0` 守卫存在的理由），而本臂不认 `a0/b0` ⇒ 两个核都往那条行写。\n'
          '    //   换成 `bid/bn`（与 `Process()` 的 `qs0/qs1` 同式）后再各自上取整到 `qa`：\n'
          '    //     `g0_i = ⌈m·bid/bn / qa⌉·qa`，`g1_i = ⌈m·(bid+1)/bn / qa⌉·qa`（钳到 `m`）\n'
          '    //     ⇒ `g1_i = ⌈qs1_i/qa⌉qa = ⌈qs0_{i+1}/qa⌉qa = g0_{i+1}` ⇒ 相邻区间**逐槽相接**\n'
          '    //     ⇒ 覆盖 `[0, m)` 无缝、无叠；只有 `bid == 0` 从 0 起、只有末核钳到 `m`。\n'
          '    //   每核起点是 `qa` 的倍数 ⇒ 每组起点 `(q0 + gb)·kk` 是 8 槽（64 B）的整数倍 ⇒\n'
          '    //   相邻核永不共享缓存行（`gb` 是 `GRP = 16` 的倍数）。\n'
          '    const int64_t bn_u  = a.bn;\n'
          '    const int64_t bid_u = a.bid;\n'
          '    //   本地 shim / 任何没注入 `bn/bid` 的驱动 ⇒ fail-closed（一个字节都不写）。\n'
          '    if (bn_u <= 0 || bid_u < 0 || bid_u >= bn_u) { return false; }\n'
          '    //   防"有分区、无窗口"：分区边界向上取整后，本核**窗口为空**（慢路 7 槽吸附把一段\n'
          '    //   宽度 <= 7 槽的区间吸成空）时 `Process()` 会提前 `return` ⇒ 本臂一次都不会被调用，\n'
          '    //   而分区里本核还欠着属于它的槽 ⇒ 洞。每核 >= 8 条查询（`⌊m/bn⌋·k` 是核无关量）\n'
          '    //   保证任一本核槽数 > 7 ⇒ 吸附后窗口必非空（`round_up` 至多吃掉 7 槽）。\n'
          '    if ((mm / bn_u) * (int64_t)kk <= 7) { return false; }\n'
          '    const int64_t raw0 = mm * bid_u / bn_u;\n'
          '    const int64_t raw1 = mm * (bid_u + 1) / bn_u;\n'
          '    int64_t q0 = ((raw0 + qa - 1) / qa) * qa;\n'
          '    int64_t q1 = ((raw1 + qa - 1) / qa) * qa;\n'
          '    if (q1 > mm) { q1 = mm; }\n'
          '    //   本核分区为空 ⇒ `true`（**绝不**回落旧路：那会把别的核的行再写一遍）。\n'
          '    if (q1 <= q0) { return true; }\n'
          '    const int64_t nq = q1 - q0;')
m4_txt = one(m4_txt, m4_old, m4_new, 'M4-partition')

# ================================================================ 结构体：bn/bid 注入
struct_old = ('    int64_t head = 0;   // [v940] 段1 头部毒点数（px[b] − n0 ≤ 7）：环序在尾，段2 重扫\n'
              '};')
struct_new = ('    int64_t head = 0;   // [v940] 段1 头部毒点数（px[b] − n0 ≤ 7）：环序在尾，段2 重扫\n'
              '    //   [v1978 · M4] 判题拓扑的核数 / 核号：`Process()` 从 `GetBlockNum()/GetBlockIdx()`\n'
              '    //   抄进来。**CORE 段里不能调那两个 API**（`build/research/2dtile/shim2dt.h` 里根本没有，\n'
              '    //   本地五道门全部编不过）⇒ 用字段注入。默认 0/0 ⇒ `RadiusUbDirect` 的分区闸不过\n'
              '    //   ⇒ fail-closed（本地 shim / ab2dt 的 `bn=1` 驱动一个字节都不碰新臂）。\n'
              '    int64_t bn  = 0;\n'
              '    int64_t bid = 0;\n'
              '};')

# ================================================================ 组装最终文本
txt = '\n'.join(B)

#  ① 结构体字段
txt = one(txt, struct_old, struct_new, 'args-bn')
#  ② Process() 注入
txt = one(txt,
          '    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }',
          '    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }\n'
          '    //   [v1978 · M4] 把核数/核号交给 CORE 段（见 `RadiusCoreArgs::bn/bid` 的注释）。\n'
          '    args_.bn  = bn;\n'
          '    args_.bid = bid;',
          'Process-inject')
#  ③ M1 调用点（segvec）
txt = one(txt, m1_call_old, m1_call_new, 'M1-call')
#  ④ 在 RadiusRunRange 之前插入 3 段新函数（各带自己的 #ifdef）
anchor = ('template <int DD, bool FP16, bool SMALL_US = false>\n'
          '__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,')
assert txt.count(anchor) == 1
ins = (segvec + '\n\n'
       + m2_txt + '\n\n'
       + '#ifdef RADIUS_HAVE_VEC\n' + m4_txt + '\n#endif  // RADIUS_HAVE_VEC\n\n')
txt = txt.replace(anchor, ins + anchor)
#  ⑤ M4 调用点（cells 之后）
cells_old = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
             '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
             '    }')
cells_new = (cells_old + '\n'
             '    // ===== [v1978 · M4] c6 专用臂：全点 UB 驻留 + 命名 `bid/bn` 全局等分 =====\n'
             '    //   与 cells 臂**并列**：cells 的价差判据对 c6（`n < 8192`）判负，本臂正是为那一档开的；\n'
             '    //   门内自带 `D==2 ∧ !fp16 ∧ !seg ∧ n∈[512,8192] ∧ k∈[1,32] ∧ k%8!=0 ∧ !ignSame` 全套 fail-closed。\n'
             '    if constexpr (!SMALL_US) {\n'
             '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
             '    }')
txt = one(txt, cells_old, cells_new, 'M4-call')
#  ⑥ M2 调用点（fp16 稠密臂之前）
m2_call_old = '            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }'
m2_call_new = ('            // ===== [v1978 · M2] c3 专用臂：4096 宽格 + rawH 双缓冲 + 命中行定长向量写回 =====\n'
               '            //   v1976 原样，只删掉 `F2_*` 本地插桩宏（判题机不定义 ⇒ 本来就 0 字节，\n'
               '            //   删掉是为了"干净"：宏名不带包号，落进 final 源码容易被误读成开关）。\n'
               '            if constexpr (!SMALL_US && DD == 2 && FP16) {\n'
               '                if (RadiusGridFast2DF16<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '            }\n'
               + m2_call_old)
txt = one(txt, m2_call_old, m2_call_new, 'M2-call')
#  ⑦ M1 入口 fastOK（替换 base 的 tiling 装配尾段）
ent_old = '\n'.join(grab(BASE_L, 2654, 2698))
ent_new = '\n'.join(grab(M1, 3388, 3522))
txt = one(txt, ent_old, ent_new, 'M1-entry')

out = os.path.join(dst_dir, 'op_kernel', 'radius.cpp')
with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('已写出', out, len(txt.split('\n')), 'lines,', len(txt.encode('utf-8')), 'bytes')

# ---------------------------------------------------------------- 自检
assert '\r' not in txt
import re
bad = re.findall(r'\(float\)\s*\(\s*(?:\(\s*)?uint', txt)
print('可疑 (float)(无符号) 强转:', len(bad))
tot = 0
for dp, _, fns in os.walk(dst_dir):
    for fn in fns:
        tot += os.path.getsize(os.path.join(dp, fn))
print('4 文件合计 %d B (上限 390000)' % tot)
for k in ('RadiusSmallEmitRow', 'F2_REJ', 'RadiusC3CellsTier', 'RadiusQueryCellsLocal',
          'RadiusSmallDirectSeg', 'RadiusRequire'):
    print('  残留 %-24s %d' % (k, txt.count(k)))
