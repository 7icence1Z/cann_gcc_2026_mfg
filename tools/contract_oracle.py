#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Radius 04 —— **独立字面参考器 + 退化/边界契约探针**（零改动、只读内核源码）。

为什么需要这个文件
------------------
`tools/radius_hostsim.py` 的 `ref_run()` 与内核**同源同义**（同一批人按同一套理解写的），
所以它 519/519 全绿只能证明"不崩、不越界、内部自洽"，不能证明语义
（`docs/research/robustness_matrix.md:15`、`docs/research/agent_audit.md:80`）。
本文件按 **`data/statements.md` 04 Radius 原文 + `ops/radius/CONTRACT.md`** 重写一份参考器，
**不 import 也不抄 hostsim 的任何代码**（CORE 段抽取也是自己按标记切的），
用它去问一个 hostsim 问不出来的问题：
    「内核的输出 == 字面契约的输出吗？在**任何**未定论解释下都 == 吗？」

两根未定论的轴（本文件只记录分歧，不下判决）
------------------------------------------
1. **窗口**：查询 i 属于 y 的第 b 批时，x 的扫描区间到底是
   `batch`=[px[b], px[b+1])（题面字面：禁止跨 batch 配对）
   / `suffix`=[px[b], N)（v84/v114 的实测最优，历史最好 0.66875）
   / `global`=[0, N)（"golden 压根不读 ptr"假说）
   / `clamp`=b 夹到 bx-1 再取批窗（v96 试过）。
2. **剔除**：`ignore_same_index=1` 时剔 `j == i`（全局号；题面字面）
   还是剔 `j-px[b] == i-py[b]`（批内号，v21/v115）。
   ⇒ **只有 px == py 且 x/y 同一份数据时两者恒等**，那才是无争议的剔除用例。

判决口径（自动、可复核）
------------------------
每个用例都算 **4 窗口 × 2 剔除 = 8 个模型**的输出：
* 8 个全相等 ⇒ **与语义家族无关** ⇒ 内核不等就是 **FAIL**，等就是 **强 PASS**；
* 8 个不全相等 ⇒ 该用例踩在未定论的轴上 ⇒ 只记录"内核落在哪个模型上"，**判"无法判定"**。
这样 "FAIL" 永远不会是"我们对窗口的理解和作者不同"造成的假警报。

怎么跑内核（不改 hostsim、不给它加参数）
----------------------------------------
生成一份 PC 可编的 `harness.cpp`：`[CORE-BEGIN]..EOF` 的**原文**（含 `KernelRadius`/`SetTiling`/
`Process`！hostsim 只抽 CORE，所以它测不到 `Process()` 的 `k==0/m<=0` 早退，也测不到
`SetTiling` 的 `seg/ignSame/o1`）+ 20 行 AscendC 空壳（`GetBlockNum`/`GetBlockIdx` 用全局量注入、
`GET_TILING_DATA_WITH_STRUCT` 直接取址）。tiling 按 `op_host/radius.cpp:57-68` 逐字段填
（host 侧依赖 gert，本地编不了，这 12 行只能等价转写）。
输出缓冲区两端各留 64 个哨兵 ⇒ 任何越界写立即暴露；`K=0/M=0` 时**整块缓冲区都不许变**。
入口调用的是内核里那个 `__global__ void radius(...)` 本身，不是它的复刻件。

用法
----
    python tools/contract_oracle.py                 # 跑全部用例，打印 ASCII 摘要
    python tools/contract_oracle.py --keep          # 保留 harness.cpp / .exe
    python tools/contract_oracle.py --json X --md Y # 另存 JSON / Markdown 表
    python tools/contract_oracle.py --kernel <path> # 换内核（默认 v114-suffixskip）
    python tools/contract_oracle.py --selftest      # 只校验参考器自身（不编 C++）

退出码 / 当前结论
-----------------
0 = 全部 PASS；1 = 有 FAIL；2 = 工具或编译出错。
v114 实测：37 例 -> 33 PASS / 3 无法判定（窗口轴未定论）/ 1 FAIL（`ex_r_underflow`：
r>0 但 r² 在 fp32 下溢成 0，内核的 `if (r2 > 0.0f)` 把整段跳过；三条内核都有这道门，
判题不可达）。家族辨识：v114 = suffix+global 36/37、v01 = clamp+global 36/37、
v102 = global+global 36/37 —— 三代各自唯一不命中的都是那个下溢探针。
详细表格见 `docs/research/contract_oracle.md`。
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEF_KERNEL = os.path.join(ROOT, 'ops', 'radius', 'v114-suffixskip', 'op_kernel', 'radius.cpp')

BEGIN = '// ======== [CORE-BEGIN] ========'
SENT = 424242          # 哨兵值（故意与 hostsim 的 777/424242 用法不同，防串味）
PAD = 64


# =============================================================================
# 1. 用例：全部手写坐标（不随机 —— 边界契约必须能手算复核）
# =============================================================================
def case(name, D, K, r, ign, px, py, x, y, fp16=0, same_xy=False, contracts=(), note='',
         groups=()):
    """构造一个用例。M = py[-1]，N = px[-1]；x 的长度必须是 N，y 的长度必须是 M。"""
    M, N = int(py[-1]), int(px[-1])
    assert len(x) == N, '%s: len(x)=%d != N=%d' % (name, len(x), N)
    assert len(y) == M, '%s: len(y)=%d != M=%d' % (name, len(y), M)
    for p in x + y:
        assert len(p) == D, '%s: 坐标维度 != D' % name
    if same_xy:
        assert x == y and px == py, '%s: same_xy 要求 x==y 且 px==py' % name
    if fp16:                       # 必须是 fp16 精确可表示的值，否则用例自己在引入量化语义
        for p in x + y:
            for v in p:
                assert float(np.float16(v)) == float(v), \
                    '%s: %r 在 fp16 里不精确（会引入量化噪声）' % (name, v)
    return dict(name=name, D=D, K=K, r=float(r), ign=int(ign), fp16=int(fp16),
                px=[int(v) for v in px], py=[int(v) for v in py],
                x=[[float(v) for v in p] for p in x],
                y=[[float(v) for v in p] for p in y],
                same_xy=bool(same_xy), contracts=list(contracts), note=note,
                groups=list(groups))


def cluster(base, D):
    """三点小簇：base、base+e0、base+e1（互相距离 1 或 √2，用 r=1.5 圈住整簇）。"""
    b = [float(base)] * D
    a = list(b); a[0] += 1.0
    c = list(b); c[1] += 1.0
    return [tuple(b), tuple(a), tuple(c)]


def build_cases():
    C = []
    add = C.append

    # ---- T0：题面功能示例（先证明参考器自己是对的） -------------------------
    add(case('T0_stmt_example', 2, 2, 1.5, 0, [0, 3], [0, 1],
             [(0, 0), (1, 0), (5, 5)], [(0, 0)],
             contracts=['T0'], note='x=[[0,0],[1,0],[5,5]] y=[[0,0]] r=1.5 K=2 → [[0 0],[0 1]]'))

    # ---- 1. r = 0 -----------------------------------------------------------
    add(case('c1_r0_dup', 2, 4, 0.0, 0, [0, 3], [0, 2],
             [(0, 0), (1, 0), (5, 5)], [(0, 0), (1, 0)],
             contracts=[1], groups=['fam_indep'],
             note='两处 d2=0 的重合点；朴素 `d2<=r*r` 会命中 ⇒ 能咬住 r=0 规则'))
    add(case('c1_r0_dup_ign', 2, 4, 0.0, 1, [0, 3], [0, 2],
             [(0, 0), (1, 0), (5, 5)], [(0, 0), (1, 0)],
             contracts=[1], groups=['fam_indep'], note='同上 + ignore_same_index=1'))
    add(case('c1_r0_fp16_d3', 3, 2, 0.0, 0, [0, 2], [0, 2],
             [(0, 0, 0), (7, 7, 7)], [(0, 0, 0), (7, 7, 7)], fp16=1,
             contracts=[1], groups=['fam_indep'], note='fp16 + D=3 + r=0 + 重合点'))

    # ---- 2. K = 0 -----------------------------------------------------------
    add(case('c2_k0', 2, 0, 1.0, 0, [0, 3], [0, 3],
             [(0, 0), (0.5, 0), (0, 0.5)], [(0, 0), (0.5, 0), (0, 0.5)],
             contracts=[2], groups=['fam_indep'],
             note='E=M*K=0；命中条件全部成立也不行 —— 缓冲区一个字节都不许写'))
    add(case('c2_k0_multi_ign', 3, 0, 2.0, 1, [0, 3, 6], [0, 3, 6],
             cluster(0, 3) + cluster(50, 3), cluster(0, 3) + cluster(50, 3),
             contracts=[2], groups=['fam_indep'], note='K=0 + 多批(bx=by=2) + ign=1'))

    # ---- 3. M = 0 / N = 0 ---------------------------------------------------
    add(case('c3_m0', 2, 4, 1.0, 0, [0, 3], [0], [(0, 0), (1, 0), (2, 0)], [],
             contracts=[3], groups=['fam_indep'], note='M=0 ⇒ E=0，不得写、不得崩'))
    add(case('c3_m0_multi', 2, 2, 1.0, 0, [0, 2, 4], [0, 0],
             [(0, 0), (1, 0), (2, 0), (3, 0)], [],
             contracts=[3], groups=['fam_indep'], note='M=0 + bx=2 + 空 y 批（Ry=2）'))
    add(case('c3_n0', 2, 4, 1.0, 0, [0], [0, 2], [], [(0, 0), (1, 0)],
             contracts=[3], groups=['fam_indep'], note='N=0（px=[0] ⇒ bx=0）⇒ 全槽 -1，不得崩'))
    add(case('c3_n0_multi', 3, 2, 1.0, 1, [0, 0], [0, 1, 2], [], [(0, 0, 0), (1, 0, 0)],
             contracts=[3], groups=['fam_indep'], note='N=0 + bx=1 + by=2 + ign=1'))
    add(case('c3_n0_fp16', 2, 2, 1.0, 0, [0], [0, 1], [], [(0, 0)], fp16=1,
             contracts=[3], groups=['fam_indep'], note='N=0 + fp16'))

    # ---- 4. 空 batch（ptr 相邻元素相等） ------------------------------------
    cl2 = [(0, 0), (1, 0), (100, 100), (101, 100)]
    add(case('c4_yempty', 2, 4, 1.5, 0, [0, 2, 2, 4], [0, 2, 2, 4], cl2, cl2,
             contracts=[4], groups=['fam_indep'],
             note='px=py=[0,2,2,4]：batch1 两侧都空（ptr 相邻相等）；两簇相距 141 ⇒ 窗口无关'))
    add(case('c4_yempty_ign', 2, 4, 1.5, 1, [0, 2, 2, 4], [0, 2, 2, 4], cl2, cl2,
             same_xy=True, contracts=[4], groups=['fam_indep'],
             note='同上 + ign=1 + x/y 同一份数据'))
    add(case('c4_xempty_tail', 2, 3, 1.5, 0, [0, 2, 2], [0, 2, 4],
             [(0, 0), (1, 0)], [(0, 0), (1, 0), (100, 100), (101, 100)],
             contracts=[4], groups=['fam_indep'],
             note='px 末批为空（px=[0,2,2]）：y 第 2 批的查询没有任何 x 候选'))
    add(case('c4_xempty_mid', 2, 2, 1.5, 0, [0, 0, 3], [0, 2, 3],
             [(0, 0), (1, 0), (2, 0)], [(0, 0), (1, 0), (100, 100)],
             contracts=[4], groups=['window_axis'],
             note='px=[0,0,3]：x 第 1 批为空但后面还有数据 ⇒ 字面=无候选，后缀/全量窗=有命中'))

    # ---- 5. bx>1, by>1, bx != by -------------------------------------------
    x5 = cluster(0, 3) + cluster(100, 3) + cluster(200, 3)
    y5 = [(0, 0, 0), (0.5, 0, 0), (100, 100, 100), (100.5, 100, 100),
          (200, 200, 200), (201, 200, 200)]
    add(case('c5_last_batch_right', 3, 4, 1.5, 0, [0, 3, 6, 9], [0, 2, 4, 6], x5, y5,
             contracts=[5], groups=['fam_indep'],
             note='3 批等长；j=N-1=8 与查询 4 同坐标 ⇒ 专打"最后一批右端 = N"（px[bx]=N）'))
    add(case('c5_bx2_by4', 2, 2, 1.0, 0, [0, 2, 4], [0, 1, 2, 3, 4],
             [(0, 0), (1, 0), (2, 0), (3, 0)], [(0, 0), (1, 0), (2, 0), (3, 0)],
             contracts=[5], groups=['window_axis'],
             note='by=4 > bx=2：查询 2、3 的 b>=bx（无对应 x 批）⇒ 字面/后缀=空，全量窗=有命中'))
    add(case('c5_bx4_by2', 2, 2, 0.6, 0, [0, 1, 2, 3, 4], [0, 2, 4],
             [(0, 0), (100, 100), (200, 200), (300, 300)],
             [(0, 0), (3, 3), (100, 100), (103, 103)],
             contracts=[5], groups=['fam_indep'],
             note='bx=4 > by=2：x 后两批无人查；每批一簇相距远 ⇒ 窗口无关'))

    # ---- 6. ign=1 且 x/y 是同一份数据（唯一无争议的剔除用例） --------------
    x6 = cluster(0, 2) + cluster(100, 2) + cluster(200, 2)
    add(case('c6_ign_same', 2, 4, 1.5, 1, [0, 3, 6, 9], [0, 3, 6, 9], x6, x6,
             same_xy=True, contracts=[6], groups=['fam_indep'],
             note='px=py、同一份 buffer、每簇三点互在 r 内 ⇒ 剔掉 (i,i) 后列表整体前移，能咬住位置'))
    add(case('c6_ign_same_bx1', 2, 2, 1.0, 1, [0, 2], [0, 2],
             [(0, 0), (1, 0)], [(0, 0), (1, 0)], same_xy=True,
             contracts=[6], groups=['fam_indep'], note='单批最简：q0 只剩 j=1，q1 只剩 j=0'))
    x6b = cluster(0, 3) + cluster(100, 3) + cluster(200, 3)
    add(case('c6_ign_same_d3_fp16', 3, 3, 1.5, 1, [0, 3, 6, 9], [0, 3, 6, 9], x6b, x6b,
             fp16=1, same_xy=True, contracts=[6, 8], groups=['fam_indep'],
             note='同上但 D=3 + fp16'))

    # ---- 7. ign=0 ⇒ 绝不剔除 ------------------------------------------------
    add(case('c7_noign_same', 2, 4, 1.5, 0, [0, 3], [0, 3],
             [(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (0, 1)], same_xy=True,
             contracts=[7], groups=['fam_indep'], note='同一份数据但 ign=0 ⇒ (i,i) 必须留在原位'))
    add(case('c7_noign_dup_diffbuf', 2, 2, 0.5, 0, [0, 3], [0, 3],
             [(0, 0), (5, 0), (10, 0)], [(0, 0), (5, 0), (10, 0)],
             contracts=[7], groups=['fam_indep'],
             note='x/y 不同 buffer，但 y[i]==x[i]；r=0.5 ⇒ 唯一命中就是 (i,i)，必须保留'))
    add(case('c7_noign_fp16_d3', 3, 1, 0.5, 0, [0, 2], [0, 2],
             [(0, 0, 0), (9, 9, 9)], [(0, 0, 0), (9, 9, 9)], fp16=1,
             contracts=[7, 8], groups=['fam_indep'], note='fp16 + D=3 + K=1 + 只有自身命中'))

    # ---- 8. fp16 / D=2 / D=3 各一组 ----------------------------------------
    add(case('c8_fp16_d2', 2, 3, 1.0, 0, [0, 4], [0, 2],
             [(0, 0), (1, 0), (0, 1), (3, 3)], [(0, 0), (0.5, 0.5)], fp16=1,
             contracts=[8], groups=['fam_indep'], note='fp16 + D=2'))
    add(case('c8_fp16_d3', 3, 4, 1.0, 0, [0, 4], [0, 1],
             [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], [(0, 0, 0)], fp16=1,
             contracts=[8], groups=['fam_indep'], note='fp16 + D=3，4 点全在 d2<=1（含 3 个恰等于）'))
    add(case('c8_f32_d3', 3, 3, 1.2, 0, [0, 4], [0, 2],
             [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)], [(0, 0, 0), (2, 2, 2)],
             contracts=[8], groups=['fam_indep'], note='fp32 + D=3，一命中一空'))

    # ---- 9. 槽位未填满 / 截断 -----------------------------------------------
    add(case('c9_partial_k8', 2, 8, 1.5, 0, [0, 3], [0, 2],
             [(0, 0), (1, 0), (5, 5)], [(0, 0), (0.5, 0)],
             contracts=[9], groups=['fam_indep'], note='K=8 但只有 2 命中 ⇒ 尾部 6 个必须恰好 (-1,-1)'))
    add(case('c9_zero_hits', 2, 4, 0.1, 0, [0, 3], [0, 2],
             [(0, 0), (1, 0), (5, 5)], [(10, 10), (11, 11)],
             contracts=[9], groups=['fam_indep'], note='0 命中 ⇒ 整段 (-1,-1)'))
    add(case('c9_exact_k', 2, 3, 1.5, 0, [0, 3], [0, 1],
             [(0, 0), (1, 0), (0, 1)], [(0, 0)],
             contracts=[9], groups=['fam_indep'], note='命中数恰好 = K ⇒ 没有尾部'))
    add(case('c9_overflow_k', 2, 2, 10.0, 0, [0, 5], [0, 1],
             [(0, 0), (1, 0), (2, 0), (3, 0), (4, 0)], [(0, 0)],
             contracts=[9], groups=['fam_indep'], note='5 个命中 > K=2 ⇒ 按扫描序截断且不得写到槽外'))

    # ---- 10. d2 恰等于 r*r（<=） / 略大（不该命中） -------------------------
    add(case('c10_eq', 2, 3, 1.0, 0, [0, 3], [0, 1],
             [(1, 0), (1.000001, 0), (0.999999, 0)], [(0, 0)],
             contracts=[10], groups=['fam_indep'],
             note='d2 恰 =1.0 必须命中；1+1e-6 必须不命中；0.999999 命中'))
    add(case('c10_eq_r11', 2, 2, 1.1, 0, [0, 1], [0, 1],
             [(1.1, 0)], [(0, 0)], contracts=[10], groups=['fam_indep'],
             note='r=1.1 不可精确表示：d2 与 r*r 是同一个 float32 乘积 ⇒ 必须命中（<= 带等号）'))
    add(case('c10_d3', 3, 4, 1.0, 0, [0, 2], [0, 1],
             [(0, 0, 1), (0, 0, 1.000001)], [(0, 0, 0)],
             contracts=[10], groups=['fam_indep'], note='D=3 贴边：d2=1.0 命中，1.000001² 不命中'))
    add(case('c10_fp16', 2, 3, 1.0, 0, [0, 2], [0, 1],
             [(1, 0), (1.0009765625, 0)], [(0, 0)], fp16=1,
             contracts=[10, 8], groups=['fam_indep'],
             note='fp16 贴边：1.0 恰命中；1+2^-10 平方后 >1 不命中'))

    # ---- 附加探针（不在 10 条主契约里，单独报） -----------------------------
    add(case('ex_r_underflow', 2, 2, 1e-30, 0, [0, 2], [0, 1],
             [(0, 0), (1, 0)], [(0, 0)],
             contracts=['EX'], groups=['fam_indep'],
             note='0<r<2.6e-23 时 host 的 r*r 在 fp32 下溢成 0；题面判据 d2<=r*r 对重合点仍应命中'))
    add(case('ex_ign_localdiff', 2, 4, 1.5, 1, [0, 4, 6], [0, 2, 6],
             [(0, 0), (1, 0), (2, 0), (3, 0), (100, 100), (101, 100)],
             [(0, 0), (3, 0), (100, 100), (101, 100), (200, 200), (201, 200)],
             contracts=['EX'], groups=['removal_axis'],
             note='px != py 且 ign=1：查询 2 的命中 j=4 在"全局剔除"下保留、在"批内号剔除"下被剔'
                  '（这正是不许拿 px!=py 当剔除标尺的原因）'))
    return C


# =============================================================================
# 2. 独立参考器（按题面原文逐字实现，numpy float32）
# =============================================================================
WINDOWS = ('batch', 'suffix', 'global', 'clamp')
REMOVALS = ('global', 'local')


def quant(c, v):
    """输入落盘后的真实数值：fp16 先量化再解码回 fp32（题面：输入可能是 fp16）。"""
    return np.float32(np.float16(v)) if c['fp16'] else np.float32(v)


def mats(c):
    D = c['D']
    x = np.array([[quant(c, v) for v in p] for p in c['x']], dtype=np.float32).reshape(-1, D)
    y = np.array([[quant(c, v) for v in p] for p in c['y']], dtype=np.float32).reshape(-1, D)
    return x, y


def r2_of(c):
    """host 的 r*r：r<=0 时为 0；否则是 float32 乘积。"""
    r = np.float32(c['r'])
    return np.float32(r * r) if r > 0 else np.float32(0.0)


def batch_of(py, i):
    """i 落在 y 的第几批：py 单调不减、允许空批 ⇒ 最大的 b 使 py[b] <= i < py[b+1]。"""
    b = -1
    for k in range(len(py) - 1):
        if py[k] <= i < py[k + 1]:
            b = k
    return b


def xrange_for(c, b, win):
    px = c['px']
    N = int(px[-1])
    bx = len(px) - 1
    if win == 'global':
        return 0, N
    if bx <= 0:
        return 0, 0
    if win == 'clamp':
        if b < 0:
            return 0, 0
        bb = b if b < bx else bx - 1
        return px[bb], px[bb + 1]
    if b < 0 or b >= bx:
        return 0, 0
    if win == 'batch':
        return px[b], px[b + 1]
    if win == 'suffix':
        return px[b], N
    raise ValueError(win)


def removed(c, i, j, b, rem):
    if not c['ign']:
        return False
    if rem == 'global':
        return j == i
    px, py = c['px'], c['py']
    bx = len(px) - 1
    bb = b if (b is not None and 0 <= b < bx) else (bx - 1 if bx > 0 else 0)
    ob = py[b] if (b is not None and 0 <= b < len(py) - 1) else 0
    return (j - px[bb]) == (i - ob)


def oracle(c, win='batch', rem='global'):
    """题面字面实现：i 升序、j 升序扫描、d2<=r*r 且未被剔除则收集，收满 K 停，其余槽 (-1,-1)。"""
    M, K, D = int(c['py'][-1]), c['K'], c['D']
    out = np.full((2, M * K), -1, dtype=np.int64)
    if K <= 0 or M <= 0:
        return out.reshape(-1)
    x, y = mats(c)
    py = c['py']
    r2 = r2_of(c)
    for i in range(M):
        b = batch_of(py, i)
        xb, xe = xrange_for(c, b, win)
        cnt = 0
        if c['r'] > 0.0:
            for j in range(xb, xe):
                d = x[j] - y[i]                      # float32 逐分量差
                d2 = d[0] * d[0] + d[1] * d[1]       # 题面: d2 = ||x[j]-y[i]||^2 (float32)
                if D == 3:
                    d2 = d2 + d[2] * d[2]
                if not (d2 <= r2):
                    continue
                if removed(c, i, j, b, rem):
                    continue
                out[0, i * K + cnt] = i
                out[1, i * K + cnt] = j
                cnt += 1
                if cnt == K:
                    break
    return out.reshape(-1)


def oracle_vec(c, win='batch'):
    """第二套（向量化）实现，只用于互相校验参考器自身，不参与判决。"""
    M, K, D = int(c['py'][-1]), c['K'], c['D']
    out = np.full((2, M * K), -1, dtype=np.int64)
    if K <= 0 or M <= 0:
        return out.reshape(-1)
    x, y = mats(c)
    r2 = r2_of(c)
    for i in range(M):
        b = batch_of(c['py'], i)
        xb, xe = xrange_for(c, b, win)
        cnt = 0
        if xb < xe and c['r'] > 0.0:
            X = x[xb:xe]
            d = X - y[i]
            d2 = d[:, 0] * d[:, 0] + d[:, 1] * d[:, 1]
            if D == 3:
                d2 = d2 + d[:, 2] * d[:, 2]
            for jj in np.nonzero(d2 <= r2)[0]:
                j = xb + int(jj)
                if c['ign'] and j == i:
                    continue
                out[0, i * K + cnt] = i
                out[1, i * K + cnt] = j
                cnt += 1
                if cnt == K:
                    break
    return out.reshape(-1)


def model_table(c):
    return {(w, m): oracle(c, w, m) for w in WINDOWS for m in REMOVALS}


def fam_independent(models):
    vals = list(models.values())
    return all(np.array_equal(vals[0], v) for v in vals[1:])


# =============================================================================
# 3. C++ 侧：内核原文 + 20 行 AscendC 空壳（hostsim 只抽 CORE，这里抽到 EOF）
# =============================================================================
PRELUDE = r'''// 自动生成 —— 不要手改。内核原文 + AscendC 空壳（PC 侧）。
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cmath>
#include <vector>

#define __aicore__
#define __gm__
#define __global__
typedef __gm__ uint8_t *GM_ADDR;
#define KERNEL_TYPE_AIV_ONLY 0
#define KERNEL_TASK_TYPE_DEFAULT(x)
#define REGISTER_TILING_DEFAULT(x)
#define GET_TILING_DATA_WITH_STRUCT(T, var, tiling) \
    const T &var = *reinterpret_cast<const T *>(tiling)

// 真机的 GetBlockNum/GetBlockIdx 由框架给；这里用全局量注入，方便按 bn/bid 逐块跑
static int64_t g_bn = 1;
static int64_t g_bid = 0;
__aicore__ inline int64_t GetBlockNum() { return g_bn; }
__aicore__ inline int64_t GetBlockIdx() { return g_bid; }

#include "radius_tiling.h"

namespace {

// ============ 内核原文（[CORE-BEGIN] .. 文件末尾，逐字节照抄，未改一字） ============
'''

DRIVER_HEAD = r'''
// ===================== 探针驱动（本文件唯一的"新"代码） =====================
struct HCase {
    int64_t id;
    int64_t D, K, M, N, bx, by, fp16, ign, samexy;
    float r;
    const void *x;      // fp32: uint32 位模式；fp16: uint16 位模式
    const void *y;
    const int64_t *px;
    const int64_t *py;
};

static const int64_t SENT = 424242;
static const int64_t PADN = 64;

// 探针自检：确认"越界写"和"漏写槽位"真的能被这两个计数器抓到（否则 PASS 是假的）
static void canary_selfcheck() {
    const int64_t E = 4;
    std::vector<int64_t> buf((size_t)(2 * E + 2 * PADN), SENT);
    buf[PADN + 2 * E] = -1;   // 故意越界写一格（逻辑区右端之外）
    buf[PADN] = -1;           // 正常写一格
    int64_t canary = 0, unwritten = 0;
    for (int64_t t = 0; t < 2 * E + 2 * PADN; ++t) {
        const bool inside = (t >= PADN && t < PADN + 2 * E);
        if (buf[(size_t)t] == SENT) { if (inside) ++unwritten; }
        else if (!inside) { ++canary; }
    }
    printf("SELFCHECK E=%lld CAN=%lld UNW=%lld expect CAN=1 UNW=7\n", (long long)E,
           (long long)canary, (long long)unwritten);
}

static void run_one(const HCase &c, int64_t bn) {
    const int64_t E = c.M * c.K;
    RadiusTilingData td;
    memset(&td, 0, sizeof(td));
    // 逐字段照 op_host/radius.cpp:57-68 填（host 侧依赖 gert，本地编不了，只能等价转写）
    td.n = (uint32_t)c.N;
    td.m = (uint32_t)c.M;
    td.d = (uint32_t)c.D;
    td.k = (uint32_t)c.K;
    td.bx = (uint32_t)c.bx;
    td.by = (uint32_t)c.by;
    td.isFp16 = (uint32_t)c.fp16;
    td.ignoreSame = (uint32_t)c.ign;
    td.r = c.r;
    td.r2 = (c.r > 0.0f) ? (c.r * c.r) : 0.0f;

    std::vector<int64_t> buf((size_t)(2 * E + 2 * PADN), SENT);
    int64_t *o = buf.data() + PADN;
    __gm__ uint8_t *xp = (__gm__ uint8_t *)c.x;
    __gm__ uint8_t *yp = (__gm__ uint8_t *)(c.samexy ? c.x : c.y);
    for (int64_t bid = 0; bid < bn; ++bid) {
        g_bn = bn;
        g_bid = bid;
        // 入口就是内核里那个 __global__ 函数本身 ⇒ Process() 的 k==0/m<=0 早退、
        // SetTiling 的 seg/ignSame/o1 全部落在被测范围内。
        radius<float>(xp, yp, (GM_ADDR)c.px, (GM_ADDR)c.py, (GM_ADDR)o, nullptr, (GM_ADDR)&td);
    }
    int64_t canary = 0, unwritten = 0;
    for (int64_t t = 0; t < 2 * E + 2 * PADN; ++t) {
        const bool inside = (t >= PADN && t < PADN + 2 * E);
        if (buf[(size_t)t] == SENT) {
            if (inside) ++unwritten;
        } else if (!inside) {
            ++canary;
        }
    }
    printf("CASE %lld BN %lld E %lld CAN %lld UNW %lld OUT", (long long)c.id, (long long)bn,
           (long long)E, (long long)canary, (long long)unwritten);
    for (int64_t t = 0; t < 2 * E; ++t) printf(" %lld", (long long)buf[(size_t)(PADN + t)]);
    printf("\n");
}

__ARRAYS__

int main() {
    canary_selfcheck();
    static const HCase cases[] = {
__CASE_TABLE__
    };
    const int bns[] = {1, 3, 7, 40};
    for (size_t ci = 0; ci < sizeof(cases) / sizeof(cases[0]); ++ci) {
        for (int k = 0; k < 4; ++k) run_one(cases[ci], bns[k]);
    }
    return 0;
}
'''


def cpp_arrays(cases, *, point_counts_from_coords=False):
    """坐标落成位模式数组（fp32→uint32 / fp16→uint16），保证与 Python 侧逐位一致。"""
    lines, rows = [], []
    for idx, c in enumerate(cases):
        if c['fp16']:
            ct = 'uint16_t'
            xb = [int(v) for p in c['x'] for v in np.array(p, dtype=np.float16).view(np.uint16)]
            yb = [int(v) for p in c['y'] for v in np.array(p, dtype=np.float16).view(np.uint16)]
        else:
            ct = 'uint32_t'
            xb = [int(v) for p in c['x'] for v in np.array(p, dtype=np.float32).view(np.uint32)]
            yb = [int(v) for p in c['y'] for v in np.array(p, dtype=np.float32).view(np.uint32)]
        lines.append('static const %s X_%d[%d] = {%s};' %
                     (ct, idx, max(len(xb), 1), ','.join('%uu' % v for v in xb)))
        lines.append('static const %s Y_%d[%d] = {%s};' %
                     (ct, idx, max(len(yb), 1), ','.join('%uu' % v for v in yb)))
        lines.append('static const int64_t PX_%d[%d] = {%s};' %
                     (idx, len(c['px']), ','.join(str(v) for v in c['px'])))
        lines.append('static const int64_t PY_%d[%d] = {%s};' %
                     (idx, len(c['py']), ','.join(str(v) for v in c['py'])))
        m = len(c['y']) if point_counts_from_coords else int(c['py'][-1])
        n = len(c['x']) if point_counts_from_coords else int(c['px'][-1])
        rows.append('        {%d, %d, %d, %d, %d, %d, %d, %d, %d, %d, %sf, (const void*)X_%d,'
                    ' (const void*)Y_%d, PX_%d, PY_%d},'
                    % (idx, c['D'], c['K'], m, n,
                       len(c['px']) - 1, len(c['py']) - 1, c['fp16'], c['ign'],
                       int(c['same_xy']), repr(c['r']), idx, idx, idx, idx))
    return '\n'.join(lines), '\n'.join(rows)


def extract_tail(kernel_path):
    with open(kernel_path, 'r', encoding='utf-8') as f:
        src = f.read()
    if BEGIN not in src:
        raise SystemExit('找不到 CORE-BEGIN 标记: %s' % kernel_path)
    if '// ======== [CORE-END] ========' not in src:
        raise SystemExit('找不到 CORE-END 标记: %s' % kernel_path)
    return src.split(BEGIN, 1)[1]


def gen_harness(cases, kernel_path, outdir):
    tail = extract_tail(kernel_path)
    arrays, table = cpp_arrays(cases)
    src = PRELUDE + tail + DRIVER_HEAD
    src = src.replace('\n__ARRAYS__', '\n' + arrays).replace('\n__CASE_TABLE__', '\n' + table)
    path = os.path.join(outdir, 'harness.cpp')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(src)
    shutil.copyfile(os.path.join(os.path.dirname(kernel_path), 'radius_tiling.h'),
                    os.path.join(outdir, 'radius_tiling.h'))
    return path


def build_and_run(path, outdir):
    exe = os.path.join(outdir, 'harness.exe')
    p = subprocess.run(['g++', '-O1', '-std=c++17', '-w', '-o', exe, path, '-I' + outdir],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    if p.returncode != 0:
        sys.stderr.write('g++ 编译失败:\n' + (p.stderr or '')[:6000] + '\n')
        raise SystemExit(2)
    r = subprocess.run([exe], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode != 0:
        sys.stderr.write('harness 退出码 %d\n' % r.returncode)
        sys.stderr.write((r.stderr or '')[:4000])
    return r.stdout


def parse_out(txt):
    got = {}
    for line in txt.splitlines():
        t = line.split()
        if not t or t[0] != 'CASE':
            continue
        idx, bn = int(t[1]), int(t[3])
        rec = {'E': int(t[5]), 'CAN': int(t[7]), 'UNW': int(t[9])}
        assert t[10] == 'OUT', line
        rec['out'] = [int(v) for v in t[11:]]
        assert len(rec['out']) == 2 * rec['E'], line
        got[(idx, bn)] = rec
    return got


# =============================================================================
# 4. 判决
# =============================================================================
def short_models(ms):
    if len(ms) == 8:
        return '全部'
    return ','.join('%s+%s' % (w, r) for w, r in ms) if ms else '无（不在已知家族里！）'


def judge(models, fam, rec):
    keys = list(models.keys())
    matching = [k for k in keys if np.array_equal(models[k], rec['out'])]
    if rec['CAN'] > 0:
        return 'FAIL', '越界写：逻辑区外有 %d 个 int64 被改写（E=%d）' % (rec['CAN'], rec['E'])
    if rec['UNW'] > 0:
        return 'FAIL', '有 %d 个槽位没被写（应为命中或 -1）' % rec['UNW']
    if rec['E'] == 0:
        return 'PASS', 'E=0：整块缓冲区零写入（含两端哨兵）'
    if fam:
        if len(matching) == len(keys):
            return 'PASS', '4 窗×2 剔除 = 8/8 模型全等，且内核与之一致'
        lit = models[('batch', 'global')]
        return 'FAIL', '与 8 个模型全不等；首处差异 slot=%d got=%d want=%d' % (
            first_diff(lit, rec['out']), rec['out'][first_diff(lit, rec['out'])],
            int(lit[first_diff(lit, rec['out'])]) if first_diff(lit, rec['out']) < len(lit) else -99)
    vs_lit = np.array_equal(models[('batch', 'global')], rec['out'])
    return '无法判定', '字面壳(batch+全局剔除)%s；内核落在 %d/8 个模型上：%s' % (
        '相同' if vs_lit else '不同', len(matching), short_models(matching))


def first_diff(want, got):
    for k in range(min(len(want), len(got))):
        if int(want[k]) != int(got[k]):
            return k
    return min(len(want), len(got)) - 1


VERDICT_EN = {'PASS': 'PASS', 'FAIL': 'FAIL', '无法判定': 'NA'}


def en_reason(rec, fam, matching, nmodels):
    if rec['CAN'] > 0:
        return 'canary breach: %d int64 written outside the logical span' % rec['CAN']
    if rec['UNW'] > 0:
        return '%d slots left untouched (must be hit or -1)' % rec['UNW']
    if rec['E'] == 0:
        return 'E=0: whole buffer untouched (sentinels included)'
    if fam:
        return 'all 8 models agree and kernel matches' if len(matching) == nmodels \
            else 'kernel matches none of the 8 models'
    return 'window/removal family ambiguous (kernel fits %d/%d models)' % (len(matching), nmodels)


# =============================================================================
# 5. 主流程
# =============================================================================
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', default=DEF_KERNEL)
    ap.add_argument('--workdir', default=os.path.join(ROOT, 'build', 'contract_oracle'))
    ap.add_argument('--keep', action='store_true')
    ap.add_argument('--json', default=None)
    ap.add_argument('--md', default=None)
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--strict', action='store_true', help='require the public statement model: batch+global')
    a = ap.parse_args()

    cases = build_cases()

    # --- 参考器自检：两套独立实现（逐查询标量循环 vs 向量化 numpy）逐位一致 ---
    self_bad = 0
    for c in cases:
        for w in WINDOWS:
            if not np.array_equal(oracle(c, w, 'global'), oracle_vec(c, w)):
                self_bad += 1
                print('[SELFTEST FAIL] %s win=%s: 标量/向量两套参考器不一致' % (c['name'], w))
    t0 = [int(v) for v in oracle(cases[0], 'batch', 'global')]
    if t0 != [0, 0, 0, 1]:
        self_bad += 1
        print('[SELFTEST FAIL] 题面示例: got %s want [0,0,0,1]' % t0)
    if a.selftest:
        print('selftest: %d mismatches (0 = oracle self-consistent, T0 stmt example reproduced)' % self_bad)
        return 0 if self_bad == 0 else 1

    os.makedirs(a.workdir, exist_ok=True)
    path = gen_harness(cases, os.path.abspath(a.kernel), a.workdir)
    txt = build_and_run(path, a.workdir)
    sc = [l for l in txt.splitlines() if l.startswith('SELFCHECK')]
    if not sc or 'CAN=1 UNW=7' not in sc[0]:
        self_bad += 1
        print('[SELFTEST FAIL] 哨兵探针自检不对（应为 CAN=1 UNW=7）: %r' % (sc[:1],))
    got = parse_out(txt)
    if not got:
        sys.stderr.write('harness 没有输出。stdout 尾部:\n' + txt[-2000:] + '\n')
        return 2

    rows = []
    n_fail = n_pass = n_na = 0
    for idx, c in enumerate(cases):
        models = model_table(c)
        fam = fam_independent(models)
        recs = [got[(idx, bn)] for bn in (1, 3, 7, 40)]
        bn_agree = all(r['out'] == recs[0]['out'] and r['CAN'] == 0
                       and r['UNW'] == recs[0]['UNW'] for r in recs)
        verdict, detail = judge(models, fam, recs[0])
        if not bn_agree:
            verdict, detail = 'FAIL', 'blockDim=1/3/7/40 结果不一致（' + detail + '）'
        matching = [k for k in models if np.array_equal(models[k], recs[0]['out'])]
        en = en_reason(recs[0], fam, matching, len(models))
        if a.strict and verdict == '无法判定':
            verdict = 'PASS' if ('batch', 'global') in matching else 'FAIL'
            en = 'matches public statement' if verdict == 'PASS' else 'differs from public statement'
        if verdict == 'PASS':
            n_pass += 1
        elif verdict == 'FAIL':
            n_fail += 1
        else:
            n_na += 1
        rows.append(dict(idx=idx, name=c['name'], contracts=c['contracts'], groups=c['groups'],
                         fam_indep=bool(fam), verdict=verdict, detail=detail, note=c['note'],
                         D=c['D'], K=c['K'], M=int(c['py'][-1]), N=int(c['px'][-1]),
                         bx=len(c['px']) - 1, by=len(c['py']) - 1, r=c['r'],
                         ign=c['ign'], fp16=c['fp16'], same_xy=int(c['same_xy']),
                         canary=recs[0]['CAN'], unwritten=recs[0]['UNW'],
                         bn_agree=bool(bn_agree),
                          en=en,
                         got=recs[0]['out'],
                         models={'%s+%s' % k: [int(v) for v in m] for k, m in models.items()}))

    print('kernel: %s' % os.path.relpath(os.path.abspath(a.kernel), ROOT))
    print('cases=%d  PASS=%d  FAIL=%d  NA=%d  oracle_selftest_bad=%d'
          % (len(cases), n_pass, n_fail, n_na, self_bad))
    for r in rows:
        print('  #%-2d %-22s fam_indep=%-5s %-4s %s'
              % (r['idx'], r['name'], r['fam_indep'], VERDICT_EN[r['verdict']], r['en']))

    # 家族辨识：这个内核对 8 个模型各命中多少条用例（最高分那个就是它的语义家族）
    score = {}
    for w in WINDOWS:
        for rem in REMOVALS:
            key = w + '+' + rem
            score[key] = sum(1 for r in rows if r['got'] == r['models'][key])
    best = max(score.items(), key=lambda kv: kv[1])
    print('family fit: %s -> %d/%d cases (runner-up %s)' % (
        best[0], best[1], len(rows),
        sorted(((-v, k) for k, v in score.items() if k != best[0]))[0][1]))

    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(dict(kernel=os.path.abspath(a.kernel), rows=rows, family_fit=score,
                           n_pass=n_pass, n_fail=n_fail, n_na=n_na,
                           oracle_selftest_bad=self_bad), f, ensure_ascii=False, indent=1)
        print('json -> %s' % a.json)
    if a.md:
        with open(a.md, 'w', encoding='utf-8') as f:
            f.write('| # | 用例 | 契约 | 家族无关 | 判决 | 证据 |\n|---|---|---|---|---|---|\n')
            for r in rows:
                f.write('| %d | `%s` | %s | %s | %s | %s |\n'
                        % (r['idx'], r['name'], ','.join(str(v) for v in r['contracts']),
                           '是' if r['fam_indep'] else '否', r['verdict'],
                           r['detail'].replace('|', '/')))
        print('md -> %s' % a.md)

    if not a.keep:
        for fn in ('harness.cpp', 'harness.exe', 'radius_tiling.h'):
            try:
                os.remove(os.path.join(a.workdir, fn))
            except OSError:
                pass
    return 1 if (n_fail or self_bad) else 0


if __name__ == '__main__':
    sys.exit(main())
