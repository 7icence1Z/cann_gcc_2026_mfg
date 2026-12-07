# -*- coding: utf-8 -*-
"""第 6 轮定稿：cells 臂的重扫结构（源码级）+ 三面容量墙 + v735 A/B 的归因错位。

源码事实（ops/radius/v940-c2vec/op_kernel/radius.cpp，逐行核过）
  L1424  RadiusCellUB::slab = 2048, packet = 2048, capacity = 4096
  L1444  rows  = 8192 × uint16   @ 154 KiB    ← 每 cell 的查询行号，上限 8192
  L1446  ys    = 3×512 float    @ 170 KiB    ← 组宽 512 的硬容量
  L1447  counts= 512 int32      @ 170 KiB+6144
  L1455  static_assert(170*1024+6144+512*4 <= 192512)  ⇒ 末端 182 272，余量 10 240 B
  L1431  packed(d) = capacity = 4096 float  ⇒ used ≤ 4096，al = (used+63)&~63 ≤ 4096
  L1494  RadiusCellRows: for(st=0; st<length; st+=u.slab)，L1497 RadiusCellLoad(u, a.**y**) ⇒ 扫**查询点**
  L1758  length = a.m 的 ≤65536 分片          ⇒ Rows 的成本 ∝ m（不是 n）
  L1759  Rows 每 cell 调一次                  ⇒ 每核 nc 遍**查询**扫描
  L1634  RadiusCellGroup: for(st=0; st<a.n; st+=u.slab)，L1637 Load(u, a.**x**) ⇒ 扫**数据点**
  L1761  Group 每 (cell, ≤512 查询组) 调一次  ⇒ 每核 nc·ceil(nq_cell/512) 遍**点**扫描
  L1701  const int nc = (a.n > 32768) ? 40 : 80;
"""
import math

P_OP, F = 73.0, 1803.0
LN15 = math.log(1.5)
SLAB = 2048.0
PACKET = 2048.0
CAP = 4096.0            # packed(d) 的 capacity ⇒ used 上限
N = {'c3': 16384.0, 'c4': 20480.0, 'c5': 57344.0}
M = {'c3': 1280.0, 'c4': 25757.0, 'c5': 5100.0}
NC = {'c3': 80, 'c4': 80, 'c5': 40}
BODY = {'c3': 3476.0, 'c4': 1638.0, 'c5': 3642.0}
US = {'c3': 69.754, 'c4': 584.988, 'c5': 266.638}
TB = {'c3': 32.367, 'c4': 85.356, 'c5': 67.390}
CORES = 40.0
ROWS_OPS = 5.0          # 4×CompareScalar + 1×GatherMask
GRP_OPS = 14.0          # 9 算术 + 1 Adds + 1 CompareScalar + 3 GatherMask
AL_KNEE = 73.0 / 0.036


def sc(us, tb):
    r = us / tb
    return 100.0 if r <= 1.0 else 100.0 / (1.0 + math.log(r) / LN15)


def account(nc, c, W=512.0):
    """返回 (每核查询扫描遍, 每核点扫描遍, 模型 op/查询, al, 组数)。"""
    nq = M[c] / CORES
    nq_cell = M[c] / nc
    groups = max(1.0, math.ceil(nq_cell / W))
    qscans = nc                                   # Rows: 每 cell 一遍查询
    pscans = nc * groups                          # Group: 每 cell × 每 512 组一遍点
    ops = (M[c] / SLAB * qscans * ROWS_OPS + N[c] / SLAB * pscans * GRP_OPS) / nq
    al = N[c] / nc
    exact = 7.0 * max(73.0, 0.036 * al) / P_OP
    return qscans, pscans, ops + exact, al, groups


o = []
P = o.append
P('=' * 104)
P('[r6] cells 臂的重扫结构：两个循环扫的是两种不同的东西，各有一个容量墙')
P('=' * 104)
P('')

P('-- 1. 源码结构（这一节全部可逐行复核）--')
P('   RadiusCellRows  (L1490, 每 cell 一次)  扫 **a.y = 查询点**，length 来自 a.m')
P('                                           每 slab 5 op：4×CompareScalar + 1×GatherMask')
P('   RadiusCellGroup (L1617, 每 cell × 每 ≤512 查询组一次)  扫 **a.x = 数据点**')
P('                                           每 slab 14 op：9 算术 + Adds + CompareScalar + 3×GatherMask')
P('   ⇒ 每核成本 = nc·(m/2048)·5  +  nc·ceil(nq_cell/512)·(n/2048)·14     （单位：op）')
P('   ⇒ ⇒ **`nc` 同时乘在两个循环上**，这是 `nc` 唯一的成本通道。')
P('')

P('-- 2. 三面容量墙（都读自 RadiusCellUB，不是估的）--')
P('   (墙 1) `bits` 上限：packed(d) capacity = 4096  ⇒ used ≤ 4096 ⇒ 一个 cell 盒里的候选 ≤ 4096')
P('          ⇒ nc ≥ n/4096 ⇒ c4 ≥ 5、c5 ≥ 14、c3 ≥ 4')
P(f'   (墙 2) `al` 拐点：al ≤ {AL_KNEE:.0f} 时 Exact 恒 7 op；超过则按 0.036·al 涨')
P(f'          ⇒ nc ≥ n/{AL_KNEE:.0f} ⇒ c4 ≥ {N["c4"]/AL_KNEE:.1f}、c5 ≥ {N["c5"]/AL_KNEE:.1f}')
P('   (墙 3) 组宽 W：ys = 3·512 float、counts = 512 int32 ⇒ W ≤ 512 是硬写')
P('          末端 = 170*1024 + 6144 + 512*4 = 182 272 B，UB 上限 192 512 ⇒ 余量 10 240 B')
P('')
P('   %-6s %12s %12s %12s %10s %s' % ('W', 'ys', 'counts', '末端B', '余量B', '是否越 UB'))
for W in (512, 640, 768, 1024, 1280, 1536):
    ys = 3 * W * 4
    cnt = W * 4
    end = 170 * 1024 + ys + cnt
    P('   %-6d %12d %12d %12d %10d %s'
      % (W, ys, cnt, end, 192512 - end, 'OK' if end <= 192512 else '**越界**'))
P('   ⇒ **W = 1024 是 UB 允许的最大组宽**（末端 190 464，余 2 048 B）；W = 1280 起越界。')
P('   ⇒ 这是 `ys`/`counts` 两个 tensor 的硬约束，与 `nc` 无关。')
P('')

P('-- 3. 现值下的两个扫描遍数（c4 / c5）--')
P('   %-4s %5s %11s %9s %7s %11s %11s %10s'
  % ('格', 'nc', 'nq_cell', '组数', 'W', '查询扫描遍', '点扫描遍', '模型op/q'))
for c in ['c4', 'c5']:
    qs, ps, ops, al, g = account(NC[c], c)
    P('   %-4s %5d %11.0f %9.0f %7d %11d %11d %10.1f'
      % (c, NC[c], M[c] / NC[c], g, 512, qs, ps, ops))
    P('   %-4s %5s %11s %9s %7s %11s %11s %10.2f   ← 实测'
      % (c, '', '', '', '', '', '', BODY[c] / P_OP))
P('')
P('   ⇒ 模型对 c4 给 %0.1f、实测 %0.2f ⇒ 偏高 %0.0f%%；对 c5 给 %0.1f、实测 %0.2f ⇒ 偏高 %0.0f%%。'
  % (account(80, 'c4')[2], BODY['c4'] / P_OP, 100 * (account(80, 'c4')[2] / (BODY['c4'] / P_OP) - 1),
     account(40, 'c5')[2], BODY['c5'] / P_OP, 100 * (account(40, 'c5')[2] / (BODY['c5'] / P_OP) - 1)))
P('   ⇒ **模型只当方向用**：它高估是因为 Rows 的标量段（L1509–1516 每 64 lane 一次 GetValue/SetValue）')
P('     与 Group 的填充槽标量段（L1672–1675）的实际叠加方式与本式不同。**绝对值不出数。**')
P('')

P('-- 4. 两个旋钮是耦合的：W 在现值下完全空转 --')
P('   组数 = ceil(nq_cell / W)，nq_cell = m/nc。')
P('   c4 现值 nc = 80 ⇒ nq_cell = 322 < 512 ⇒ **ceil 恒为 1 ⇒ W 从 512 提到 1024 一点用没有。**')
P('   ⇒ W 只有在 nq_cell > 512（即 nc < m/512 = %0.1f）时才起作用。' % (M['c4'] / 512))
P('   ⇒ ⇒ **所以两个旋钮必须同时动**：只降 nc ⇒ 组数涨上去抵消；只提 W ⇒ 组数本来就是 1。')
P('')
P('   %-4s %5s %5s %9s %6s %8s %9s %9s %10s %8s %8s'
  % ('格', 'nc', 'W', 'al', 'Exact价', '组数', '查询遍', '点扫描遍', '模型op', 'Δop', 'Δ%'))
for c in ['c4', 'c5']:
    qs0, ps0, ops0, _, _ = account(NC[c], c, 512)
    NCL = 10 if c == 'c4' else 28
    for nc, W in [(NC[c], 512), (NC[c], 1024), (NCL, 512), (NCL, 1024)]:
        qs, ps, ops, al, g = account(nc, c, W)
        exq = 7.0 * max(73.0, 0.036 * al)
        P('   %-4s %5d %5d %9.0f %6.0f %8.0f %9d %9d %10.1f %+8.2f %+7.0f%%'
          % (c, nc, W, al, exq, g, qs, ps, ops, ops - ops0, 100 * (ops / ops0 - 1)))
    P('')
P('   ⇒ (nc=10, W=1024) 是唯一把点扫描遍数真正压下来的组合：c4 从 80 降到 %d。'
  % account(10, 'c4', 1024)[1])
P('   ⇒ 但 nc=10 时 al = %0.0f，Exact = %0.0f cycle（比拐点下贵 %0.0f%%）⇒ 墙 2 刚好贴边。'
  % (N['c4'] / 10, 7 * max(73.0, 0.036 * N['c4'] / 10),
     100 * (max(73.0, 0.036 * N['c4'] / 10) / 73.0 - 1)))
P('   ⇒ ⇒ **这不是"白捡"：省的是扫描遍数，付的是 Exact 贴到拐点上的一点点。两个量级差 40 倍，所以还是赚。**')
P('')

P('-- 5. v735 的 A/B 归因错位（这条与模型精度无关）--')
P('   L1695–1700 记着 `v735` 的 nc A/B = 40 vs 80，结论「40 更好」，归因写成「格子大 ⇒ 候选少」。')
P('   但候选池只通过 `al` 影响 `Exact`，而 al ≤ 2028 时 **`Exact` 恒 7 op**（律 2′ 地板）。')
P('   ⇒ 40 vs 80 真正改变的是**点扫描遍数**（nc × 组数），不是候选池。')
P('   ⇒ ⇒ 归因方向反了：既然省的是扫描遍数，那它还能继续省 —— 而被当成"已经调过的旋钮"。')
P('')

P('-- 6. 结论（只写能站住的）--')
_t4, _m4 = account(80, 'c4')[2], BODY['c4'] / P_OP
_t5, _m5 = account(40, 'c5')[2], BODY['c5'] / P_OP
P(f'1. `nc` 是**唯一**同时乘在两个循环上的量；架构上它让每核把点扫 `nc·ceil(nq_cell/W)` 遍，')
P(f'   c4 现值 = {account(80, "c4")[1]} 遍、c5 现值 = {account(40, "c5")[1]} 遍。')
P('2. 两个旋钮**耦合**：`W` 只在 `nq_cell > 512` 时起作用，而现值 `nq_cell` 分别是')
P(f'   c4 {M["c4"]/80:.0f} / c5 {M["c5"]/40:.0f}，都 < 512 ⇒ **`W` 现在是完全空转的**。')
P('   ⇒ 只提 W 无效；只降 nc 会被组数抵消；**必须同时动**。')
P(f'3. 墙 3 允许 `W ≤ 1024`（末端 190 464 ≤ 192 512，余 2 048 B）；墙 1 `capacity 4096` 与')
P(f'   墙 2 `al 拐点 2028` 在 c4 上给出 `nc ≥ 5` / `nc ≥ 10.1` ⇒ `nc = 10` 是贴边可行。')
P(f'4. 模型绝对值不可用（c4 偏高 {100*(_t4/_m4-1):.0f}%、c5 偏高 {100*(_t5/_m5-1):.0f}%）；')
P('   **本文件不报任何 µs、不报任何均分增益。** 只报三件事：两个循环各扫什么、`nc` 乘在两者上、')
P('   `W` 与 `nc` 耦合且现值下 `W` 空转。**要出数必须先有平台读数。**')

open('build/cb01/root/r6final_out.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(o) + '\n')
print('\n'.join(o))
