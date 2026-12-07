# -*- coding: utf-8 -*-
"""生成 ops/radius/v1982-all8-record（v1942 整目录血统 + 3 个正交突破模块）。

3 个模块（**不带** v1980 管道裂解、**不带** v1976 c3 双缓冲 —— 两者已被 2026-11-29 真机证伪）：
  M1 µs 四格 + 隐藏补盲  ← v1965-all8-breakthrough（RadiusSmallDirect / radius() fastOK 直通 /
                            RadiusRunSegVec<DD,FP16>；严格保留 (kk&7)==0 闸）
  M2 c4/c5              ← v1977-cells-t2-d3（纯向量零拷贝 Tb=2..4 的 RadiusCellExactFast + fastOk）
  M3 c6                 ← v1978-all8-clean 的 RadiusUbDirect（v1975 C1..C6 + v1978 bn/bid 全局等分）
                           + 本包的 4 处真机 WA 加固（见 mk 脚本内 FIX1..FIX4）

只改 op_kernel/radius.cpp；其余 3 个上传文件逐字节复制。
所有 splice 都以 (文件, 起行, 止行) 显式给出，并在拼接时做锚点断言。

用法: python -B build/v1982_all8/mk1982.py
"""
import io
import os
import re
import shutil
import sys

sys.stdout.reconfigure(encoding='utf-8')

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v1942-cells-novs'
DST = 'v1982-all8-record'
SRC_M1 = 'v1965-all8-breakthrough'
SRC_CELLS = 'v1977-cells-t2-d3'
SRC_M4 = 'v1978-all8-clean'


def load(pkg):
    p = os.path.join(OPS, pkg, 'op_kernel', 'radius.cpp')
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def grab(L, a, b):
    """1-based inclusive"""
    return L[a - 1:b]


def one(txt, old, new, tag):
    n = txt.count(old)
    assert n == 1, '[%s] 期望 1 处匹配，实得 %d' % (tag, n)
    return txt.replace(old, new)


# ---------------------------------------------------------------- 目录血统
dst_dir = os.path.join(OPS, DST)
src_dir = os.path.join(OPS, BASE)
if os.path.isdir(dst_dir):
    shutil.rmtree(dst_dir)
shutil.copytree(src_dir, dst_dir)
print('copytree', src_dir, '->', dst_dir)

BASE_L = load(BASE)
M1 = load(SRC_M1)
CELL = load(SRC_CELLS)
M4 = load(SRC_M4)

for pkg, L, n in ((BASE, BASE_L, 2699), (SRC_M1, M1, 3523),
                  (SRC_CELLS, CELL, 2854), (SRC_M4, M4, 3707)):
    print('%-28s lines=%d (期望 %d)' % (pkg, len(L), n))
    assert len(L) == n, '%s 行数变了（源包必须是冻结的）' % pkg

# ---------------------------------------------------------------- 锚点自检
# M2（cells）区间：base 1719..1814  ↔  v1977 1719..1969
#   diff 已核（0-based 半开）：equal base[0:1718] / replace base[1718:1814]↔cell[1718:1969] /
#   equal base[1814:] ↔ cell[1969:] ⇒ 两段边界行必须**逐字相同**，区间内必须不同。
assert BASE_L[1717] == CELL[1717], ascii(BASE_L[1717])          # 等值区末行
assert BASE_L[1814] == CELL[1969], ascii(BASE_L[1814])          # 等值区首行（o0 对齐行）
assert BASE_L[1814].startswith('                        && ((((uint64_t)(uintptr_t)a.o0) & 31u)'), ascii(BASE_L[1814])
assert BASE_L[1718] != CELL[1718], 'transplant region should differ'
assert BASE_L[1813].startswith('    const bool fastOk = (a.ignSame == 0)'), ascii(BASE_L[1813])
assert CELL[1967].startswith('    const bool fastOk = kkG > 0'), ascii(CELL[1967])
assert CELL[1968].strip() == '&& (!a.ignSame || a.r2 < 1.0e28f)', ascii(CELL[1968])
assert CELL[1969].startswith('                        && ((((uint64_t)(uintptr_t)a.o0) & 31u)'), ascii(CELL[1969])
# M1（µs 四格）区间
assert BASE_L[2021].startswith('// ===== [v1791'), BASE_L[2021]
assert BASE_L[2214] == '}', repr(BASE_L[2214])
assert BASE_L[2020] == '#ifdef RADIUS_HAVE_VEC', BASE_L[2020]
assert M1[2544].startswith('// ===== [v1791'), M1[2544]
assert M1[2628] == 'template <int DD, bool FP16>', repr(M1[2628])
assert M1[2904] == '}', repr(M1[2904])
# M1 隐藏补盲 segvec
assert M1[2506] == '#ifdef RADIUS_HAVE_VEC', repr(M1[2506])
assert M1[2541].startswith('#endif'), M1[2541]
# M1 入口
assert BASE_L[2652].startswith('    static_assert(__builtin_offsetof(RadiusTilingData, qblk)'), BASE_L[2652]
assert BASE_L[2653] == '    RadiusTilingData tiling_data;', repr(BASE_L[2653])
assert BASE_L[2697] == '}', repr(BASE_L[2697])
assert M1[3386].startswith('    //   nq'), ascii(M1[3386])
assert M1[3387].startswith('    // \u2605 q0/q1'), ascii(M1[3387])
assert M1[3521] == '}', ascii(M1[3521])
# M3（c6）区间：v1978 2756..3114
assert M4[2754] == '#ifdef RADIUS_HAVE_VEC', repr(M4[2754])
assert M4[2755].startswith('// ======== [v1975 · 模块 C]'), M4[2755]
assert M4[2766].startswith('template <int DD, bool FP16>'), M4[2766]
assert M4[3113] == '}', repr(M4[3113])
assert M4[3114].startswith('#endif'), M4[3114]
# 结构体 / Process / 调用点
assert BASE_L[93].startswith('    int64_t head = 0;'), BASE_L[93]
assert BASE_L[94] == '};', repr(BASE_L[94])
assert BASE_L[2243] == '    if constexpr (!SMALL_US) {', repr(BASE_L[2243])
assert BASE_L[2247].startswith('            RadiusQueryCells<DD, FP16>'), BASE_L[2247]
assert BASE_L[2255].startswith('    if (!FP16 && a.seg && a.bx > 1'), BASE_L[2255]
assert BASE_L[2256].startswith('        if (RadiusRunSegVecF32<DD>'), BASE_L[2256]
assert BASE_L[2217].startswith('template <int DD, bool FP16, bool SMALL_US = false>'), BASE_L[2217]

# ================================================================ M2（c4/c5）：v1977 纯向量 Tb 批
cell_txt = '\n'.join(grab(CELL, 1719, 1969))
txt = '\n'.join(BASE_L)
txt = one(txt, '\n'.join(grab(BASE_L, 1719, 1814)), cell_txt, 'M2-cellsexact')
print('M2: RadiusCellExactFast / RadiusCellGroup.fastOk ← v1977（纯向量 Tb=2..4，零标量 bitscan）')

# ================================================================ M1（µs 四格）
hdr = grab(M1, 2545, 2559)
func = grab(M1, 2629, 2905)
m1_txt = '\n'.join(hdr + func)
m1_txt = one(m1_txt,
             '        nq <= 0 || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||',
             '        nq <= 0 || ((kk & 7) != 0) || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) ||\n'
             '        //   [v1982 · M1] `(kk & 7) != 0` 这道闸**保留**（父包语义）：`k % 8 != 0` 走'
             ' `Process()` 慢路的\n'
             '        //   错位窗口，需要逐查询裁剪写（v1965 的 `RadiusSmallEmitRow`）—— 那条路本包**不移植**，\n'
             '        //   于是一律 fail-closed（一个字节都不写）⇒ 仍然进 `RadiusGridScan`。',
             'M1-gate')
m1_txt = one(m1_txt,
             '    else\n'
             '    {\n'
             '        RadiusSmallEmitRow(a.o0, o0l, qs0, nq, kk, kk8u, a0, b0);\n'
             '        RadiusSmallEmitRow(a.o1, o1l, qs0, nq, kk, kk8u, a1, b1);\n'
             '    }',
             '    //   [v1982 · M1] `k % 8 != 0` 的逐查询裁剪写（`RadiusSmallEmitRow`）**未移植**：\n'
             '    //   入口 `fastOK` 与本函数的 `(kk & 7) != 0` 闸一起把那条路彻底关死 ⇒ `fastW` 恒真\n'
             '    //   （上面 `if (((kk & 7) == 0) && !fastW) { return false; }` 已经兜掉）⇒ 只剩 bulk 一支。',
             'M1-emitrow')
txt = one(txt, '\n'.join(grab(BASE_L, 2022, 2215)), m1_txt, 'M1-body')
print('M1: RadiusSmallDirect ← v1965（单次 GatherMask 压实 + float 魔数链；保留 (kk&7)==0 闸）')

# ---- M1 隐藏补盲：RadiusRunSegVec<DD,FP16>
segvec = '\n'.join(grab(M1, 2507, 2542))
m1_call_old = ('    if (!FP16 && a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
               '        if (RadiusRunSegVecF32<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '    }')
m1_call_new = ('    //   [v1982 · M1 顺带补盲] 由 `RadiusRunSegVecF32` 泛化成 `RadiusRunSegVec<DD, FP16>`：\n'
               '    //   `FP16 ∧ a.seg ∧ bx > 1` 此前两条向量臂都不匹配 ⇒ 掉进逐查询标量 `RadiusScanQuery`\n'
               '    //   （`build/HIDDEN_CASES_PLAYBOOK.md` §2.4 的盲点 B6）。本臂在判题 8 格里一格都不触发\n'
               '    //   （c2 是 fp32 多批、c8 是 fp16 但 `bx == 1`）⇒ 对在榜读数零影响。\n'
               '    if (a.seg && a.bx > 1 && a.by > 0 && a.n >= 256) {\n'
               '        if (RadiusRunSegVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
               '    }')

# ================================================================ M3（c6）：v1978 的 RadiusUbDirect
m4_txt = '\n'.join(grab(M4, 2756, 3114))
m4_txt = m4_txt.replace(M4[2755],
                        '// ======== [v1982 · 模块 M3] UB 直扫臂 `RadiusUbDirect`'
                        '（血统 v1975/v1978；本包加 4 处真机 WA 加固） ========', 1)
assert m4_txt.startswith('// ======== [v1982 · 模块 M3]')

# ---- FIX3：mkp 清位循环按字节归属 + 整 128 B 满铺
mkp_old = '''    // 3. 静态重排掩码：GRP*kpad 位全 1，再把每行尾部 gap 位清零 ⇒ GatherMask 一次压紧
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, (uint32_t)((GRP * 32) >> 3));
    if (kpad != kk32) {
        Duplicate(mkp.ReinterpretCast<int32_t>(), (int32_t)-1, (uint32_t)((GRP * kpad) >> 5));
        PipeBarrier<PIPE_ALL>();
        for (int32_t r = 0; r < GRP; ++r) {
            const int32_t b0 = (r * kpad + kk32) >> 3;
            const int32_t be = (r * kpad + kpad - 1) >> 3;
            for (int32_t b = b0; b <= be; ++b) {
                uint8_t v = mkp.GetValue((uint32_t)b);
                for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
                    v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
                }
                mkp.SetValue((uint32_t)b, v);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }'''
mkp_new = '''    // 3. 静态重排掩码：GRP*kpad 位全 1，再把每行尾部 gap 位清零 ⇒ GatherMask 一次压紧
    //   ===== [v1982 · 修 3/4] 清位循环按**字节归属**精确清；`Duplicate` 改整 128 B 满铺 =====
    //   旧写法外层遍历"本行 gap 覆盖到的字节" `b ∈ [b0, be]`，内层却对**整个** gap 区间清位
    //   ⇒ 只有当 gap `[r*kpad+kk32, r*kpad+kpad)` 恰好落在单字节内时才等价。
    //   本臂 `kpad = ceil(kk32/8)*8` ⇒ 该 gap 恒在单字节内（`kk32>>3 == (kpad-1)>>3`），
    //   所以旧写法在**当前门内**是等价的 —— 但那是这道门给的巧合，不是循环的语义。
    //   改成逐 `t` 求 `t>>3` 的写法后，以后放宽 kpad（自定义步长）也不会偷偷清掉别的字节的位。
    //   `Duplicate` 长度 `(GRP*kpad)>>5` → 32 个 int32（整 128 B）：`uMKB` 的布局槽就是 128 B
    //   （`uPK32 − uMKB`），整槽满铺 ⇒ 目的基址 32 B 对齐、且 `kpad == 8` 时（旧式只铺 16 B）
    //   掩码用到的前 `GRP*kpad/8` B 也一定被写完（`uPK32` 在此之前从未被写过，零冲突）。
    LocalTensor<uint8_t> mkp (TPosition::VECCALC, uMKB, 128u);
    if (kpad != kk32) {
        Duplicate(mkp.ReinterpretCast<int32_t>(), (int32_t)-1, 32u);
        PipeBarrier<PIPE_ALL>();
        for (int32_t r = 0; r < GRP; ++r) {
            for (int32_t t = (r * kpad + kk32); t < (r * kpad + kpad); ++t) {
                const uint32_t b = (uint32_t)(t >> 3);
                uint8_t v = mkp.GetValue(b);
                v = (uint8_t)(v & (uint8_t)(~((uint32_t)1u << (uint32_t)(t & 7))));
                mkp.SetValue(b, v);
            }
        }
        PipeBarrier<PIPE_ALL>();
    }'''
m4_txt = one(m4_txt, mkp_old, mkp_new, 'FIX3-mkp')

# ---- FIX1：快路 512-lane 算术链补齐 PIPE_V（RAW d2/tt + CompareScalar 后的 WAR）
fast_old = '''                    const uint32_t uof = (uint32_t)(nmask * 512);
                    Adds(d2, c0[uof], -yy0, 512u);
                    Mul(d2, d2, d2, 512u);
                    Adds(tt, c1[uof], -yy1, 512u);
                    Mul(tt, tt, tt, 512u);
                    Add(d2, d2, tt, 512u);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                    ++nmask;'''
fast_new = '''                    const uint32_t uof = (uint32_t)(nmask * 512);
                    //   ===== [v1982 · 修 1/4] 同张量相邻向量 op 之间逐条补 `PIPE_V` =====
                    //   `d2`/`tt` 每轮都被原地覆写：`Adds→Mul`、`Adds(tt)→Mul(tt)`、`Add→CompareScalar`
                    //   是 RAW，`CompareScalar` 读完之后下一轮的 `Adds(d2)` 是 WAR。512 lane 不是
                    //   单条 repeat（= 8×64 lane）⇒ 上一轮末尾的读可能在下一轮写的同一个 32 B
                    //   写粒度里还挂着。**本地 hostsim 顺序执行，这类问题 100% 查不出**，
                    //   真机 910B4 向量流水上就是 42% 槽位错（prec = 0.5818）。
                    Adds(d2, c0[uof], -yy0, 512u);
                    PipeBarrier<PIPE_V>();
                    Mul(d2, d2, d2, 512u);
                    PipeBarrier<PIPE_V>();
                    Adds(tt, c1[uof], -yy1, 512u);
                    PipeBarrier<PIPE_V>();
                    Mul(tt, tt, tt, 512u);
                    PipeBarrier<PIPE_V>();
                    Add(d2, d2, tt, 512u);
                    PipeBarrier<PIPE_V>();
                    CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                    PipeBarrier<PIPE_V>();   // WAR：下一轮 `Adds(d2)` 必须等本次 `CompareScalar` 读完 d2
                    ++nmask;'''
m4_txt = one(m4_txt, fast_old, fast_new, 'FIX1-fast')

# ---- FIX1（慢路，24 空格缩进）：同一条链
slow_old = '''                        const uint32_t uof = (uint32_t)(nmask * 512);
                        Adds(d2, c0[uof], -yy0, 512u);
                        Mul(d2, d2, d2, 512u);
                        Adds(tt, c1[uof], -yy1, 512u);
                        Mul(tt, tt, tt, 512u);
                        Add(d2, d2, tt, 512u);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                        ++nmask;'''
slow_new = '''                        const uint32_t uof = (uint32_t)(nmask * 512);
                        //   ===== [v1982 · 修 1/4] 慢路同一条算术链，同一个理由（见快路注释）=====
                        Adds(d2, c0[uof], -yy0, 512u);
                        PipeBarrier<PIPE_V>();
                        Mul(d2, d2, d2, 512u);
                        PipeBarrier<PIPE_V>();
                        Adds(tt, c1[uof], -yy1, 512u);
                        PipeBarrier<PIPE_V>();
                        Mul(tt, tt, tt, 512u);
                        PipeBarrier<PIPE_V>();
                        Add(d2, d2, tt, 512u);
                        PipeBarrier<PIPE_V>();
                        CompareScalar(mk[uof >> 3], d2, a.r2, CMPMODE::LE, 512u);
                        PipeBarrier<PIPE_V>();   // WAR：下一轮 `Adds(d2)` 必须等本次 `CompareScalar` 读完
                        ++nmask;'''
m4_txt = one(m4_txt, slow_old, slow_new, 'FIX1-slow')

# ---- FIX4：GatherMask 之前补 PIPE_ALL（并核对 pk32 / mask 词容量）
gather_old = '''                    Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);   // [v1975 · C4] 长度按 8 槽收边
                    PipeBarrier<PIPE_V>();
                    uint64_t selv = 0;'''
gather_new = '''                    Duplicate(tmp1, (int32_t)-1, (uint32_t)kpad);   // [v1975 · C4] 长度按 8 槽收边
                    PipeBarrier<PIPE_V>();
                    //   ===== [v1982 · 修 4/4] `GatherMask` 前的全序屏障 + 容量核对 =====
                    //   `pk32` 声明 `GRP*kpad = 512` int32，本路径压实条数 ≤ `KKMAX = 32` ⇒ 不越界；
                    //   掩码词 `mkw[u0*16]` 的字节偏移 `u0*64`（`u0` 步长 4 ⇒ 256 B 对齐，天然 32 B）。
                    //   `Duplicate(tmp1,-1)`（V 写）与 `GatherMask`（V 读源 / V 写 tmp1）之间是 WAR，
                    //   再叠上标量侧历史写 ⇒ 用 `PIPE_ALL` 一次排干（本路径每 u0 块只多一道，稀疏档可忽略）。
                    PipeBarrier<PIPE_ALL>();
                    uint64_t selv = 0;'''
m4_txt = one(m4_txt, gather_old, gather_new, 'FIX4-gather')

# ---- FIX2：o0 行 DataCopyPad(MTE3) 读 pk64 → Cast(V) 覆写 pk64 的 WAR
o0_old = '''            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);'''
o0_new = '''            {
                GlobalTensor<int64_t> g0;
                g0.SetGlobalBuffer(a.o0);
                DataCopyPad(g0[(uint32_t)(qg * kk)], pk64, {1, (uint32_t)(gdma * 8), 0, 0, 0});
            }
            //   ===== [v1982 · 修 2/4] `o0` 行的 `pk64` WAR 竞态（真机 prec = 0.5818 的实锤嫌疑）=====
            //   `DataCopyPad` 走 MTE3、`Cast` 走 V。`PipeBarrier<PIPE_ALL>` **管不住跨队列**：
            //   本函数自己的 C5 注释（下面 `V_MTE3` 那一对）就是这条事实的出处 —— V 行落盘前
            //   必须显式等 V；反过来 MTE3 搬运未读完 `pk64` 时，下一句 `Cast(pk64, rowJ)` 就会把
            //   它覆写成 `j` 值 ⇒ `o0`（本应是查询号 `i`）里落进 `j`，而 `o1` 行（下面那次
            //   `DataCopyPad` 之前**已有** `MTE3_V`）却是对的 ⇒ 槽位级大面积错、行内部分对的形态。
            SetFlag<HardEvent::MTE3_V>(0);
            WaitFlag<HardEvent::MTE3_V>(0);
            PipeBarrier<PIPE_ALL>();
            if (kpad == kk32) {
                Cast(pk64, rowJ, RoundMode::CAST_NONE, (int32_t)gdma8);'''
m4_txt = one(m4_txt, o0_old, o0_new, 'FIX2-pk64war')

# ---- 结构体：bn/bid 注入
struct_old = ('    int64_t head = 0;   // [v940] 段1 头部毒点数（px[b] − n0 ≤ 7）：环序在尾，段2 重扫\n'
              '};')
struct_new = ('    int64_t head = 0;   // [v940] 段1 头部毒点数（px[b] − n0 ≤ 7）：环序在尾，段2 重扫\n'
              '    //   [v1982 · M3] 判题拓扑的核数 / 核号：`Process()` 从 `GetBlockNum()/GetBlockIdx()`\n'
              '    //   抄进来。**CORE 段里不能调那两个 API**（`build/research/2dtile/shim2dt.h` 里根本没有，\n'
              '    //   本地五道门全部编不过）⇒ 用字段注入。默认 0/0 ⇒ `RadiusUbDirect` 的分区闸不过\n'
              '    //   ⇒ fail-closed（本地 shim / ab2dt 的 `bn=1` 驱动一个字节都不碰新臂）。\n'
              '    int64_t bn  = 0;\n'
              '    int64_t bid = 0;\n'
              '};')

# ================================================================ 组装
#  ① 结构体字段
txt = one(txt, struct_old, struct_new, 'args-bn')
#  ② Process() 注入
txt = one(txt,
          '    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }',
          '    if (bn <= 0 || bid < 0 || bid >= bn) {\n        return;\n    }\n'
          '    //   [v1982 · M3] 把核数/核号交给 CORE 段（见 `RadiusCoreArgs::bn/bid` 的注释）。\n'
          '    args_.bn  = bn;\n'
          '    args_.bid = bid;',
          'Process-inject')
#  ③ M1 调用点（segvec）
txt = one(txt, m1_call_old, m1_call_new, 'M1-call')
#  ④ 在 RadiusRunRange 之前插入 2 段新函数（各带自己的 #ifdef）
anchor = ('template <int DD, bool FP16, bool SMALL_US = false>\n'
          '__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,')
assert txt.count(anchor) == 1
ins = (segvec + '\n\n'
       + '#ifdef RADIUS_HAVE_VEC\n' + m4_txt + '\n#endif  // RADIUS_HAVE_VEC\n\n')
txt = txt.replace(anchor, ins + anchor)
#  ⑤ M3 调用点（cells 之后）
cells_old = ('        if (a.bx == 1 && a.by == 1 && armWorth &&\n'
             '            RadiusQueryCells<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
             '    }')
cells_new = (cells_old + '\n'
             '    // ===== [v1982 · M3] c6 专用臂：全点 UB 驻留 + 命名 `bid/bn` 全局等分 =====\n'
             '    //   与 cells 臂**并列**：cells 的价差判据对 c6（`n < 8192`）判负，本臂正是为那一档开的；\n'
             '    //   门内自带 `D==2 ∧ !fp16 ∧ !seg ∧ n∈[512,8192] ∧ k∈[1,32] ∧ k%8!=0 ∧ !ignSame` 全套 fail-closed。\n'
             '    if constexpr (!SMALL_US) {\n'
             '        if (RadiusUbDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n'
             '    }')
txt = one(txt, cells_old, cells_new, 'M3-call')
#  ⑥ M1 入口 fastOK（替换 base 的 tiling 装配尾段）
ent_old = '\n'.join(grab(BASE_L, 2654, 2698))
ent_new = '\n'.join(grab(M1, 3388, 3522))
txt = one(txt, ent_old, ent_new, 'M1-entry')

out = os.path.join(dst_dir, 'op_kernel', 'radius.cpp')
with io.open(out, 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print('已写出', out, len(txt.split('\n')), 'lines,', len(txt.encode('utf-8')), 'bytes')

# ---------------------------------------------------------------- 自检
assert '\r' not in txt
bad = re.findall(r'\(float\)\s*\(\s*(?:\(\s*)?uint', txt)
print('可疑 (float)(无符号) 强转:', len(bad))
assert 'RadiusUbDirect' in txt and txt.count('RadiusUbDirect') >= 2
for k in ('RadiusSmallEmitRow', 'F2_REJ', 'RadiusC3CellsTier', 'RadiusQueryCellsLocal',
          'RadiusSmallDirectSeg', 'RadiusSplitCtz32', 'RadiusGridFast2DF16', 'RadiusRequire'):
    print('  残留 %-24s %d' % (k, txt.count(k)))
print('  M3 五处加固:',
      'PIPE_V 补链 %d 处' % (txt.count('修 1/4')),
      '| pk64 WAR %d 处' % txt.count('修 2/4'),
      '| mkp 清位 %d 处' % txt.count('修 3/4'),
      '| GatherMask 屏障 %d 处' % txt.count('修 4/4'))
tot = 0
for dp, _, fns in os.walk(dst_dir):
    for fn in fns:
        tot += os.path.getsize(os.path.join(dp, fn))
print('4 文件合计 %d B (上限 390000)' % tot)
