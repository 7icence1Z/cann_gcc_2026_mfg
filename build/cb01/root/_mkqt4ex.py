# -*- coding: utf-8 -*-
"""生成 build/cb01/root/QT4EX.md —— 第 10 轮：`Exact` 单价拆分 + `T` 铺 lane 适用性证明。"""
import math, io

F_CLK, DENSE, T0, LN15 = 1803.0, 0.156, 3.547, math.log(1.5)
TB = {'c4': 85.356, 'c5': 67.390}
US = {'c4': 584.988, 'c5': 266.638}
B = {'c4': 40.0, 'c5': 40.0}
M = {'c4': 25757.0, 'c5': 5100.0}
AL = {'c4': 504.0, 'c5': 1610.0}
RG = {'c4': 46.5, 'c5': 233.0}
NOPS = 7.0


def sc(us, tb):
    return 100.0 if us <= tb else 100.0 / (1.0 + math.log(us / tb) / LN15)


body = {c: (US[c] - T0) * F_CLK / (M[c] / B[c]) for c in TB}
ex = {c: body[c] - RG[c] for c in TB}
pop = {c: ex[c] / NOPS for c in TB}
c1 = (pop['c5'] - pop['c4']) / (AL['c5'] - AL['c4'])
c0 = pop['c4'] - c1 * AL['c4']
cur = {c: sc(US[c], TB[c]) for c in TB}
tbb = {c: (TB[c] - T0) * F_CLK / (M[c] / B[c]) for c in TB}


def proj(c, t, cc1):
    cc0 = pop[c] if cc1 == 0.0 else (pop[c] - cc1 * AL[c])
    e = NOPS * (cc0 / t + cc1 * AL[c])
    bd = e + RG[c]
    us = bd * (M[c] / B[c]) / F_CLK + T0
    s = sc(us, TB[c])
    return e, bd, us, s, (s - cur[c]) / 8.0


rows = []
for t in (1, 2, 4, 8):
    for lab, cc1 in (('A `c1=0`', 0.0), ('B 拟合', c1)):
        e, bd, us, s, dm = proj('c4', t, cc1)
        rows.append('| %d | %s | %.1f | %.1f | %.1f | %.2f | %+.2f |' % (t, lab, e, bd, us, s, dm))
TBL = '\n'.join(rows)

A4 = proj('c4', 4, 0.0)[4]
B4 = proj('c4', 4, c1)[4]
A5 = proj('c5', 2, 0.0)[4]
B5 = proj('c5', 2, c1)[4]
ACEIL = NOPS * c1 * AL['c4'] + RG['c4']
UCEIL = ACEIL * (M['c4'] / B['c4']) / F_CLK + T0
SCEIL = sc(UCEIL, TB['c4'])
DMEIL = (SCEIL - cur['c4']) / 8.0
NEEDA = NOPS * pop['c4'] / (tbb['c4'] - RG['c4'])
NEED5 = NOPS * pop['c5'] / (tbb['c5'] - RG['c5'])
C5LANE = NOPS * c1 * AL['c5']

D = {
    '__B4__': '%+.2f' % B4, '__A4__': '%+.2f' % A4,
    '__C0__': '%.0f' % c0, '__C1__': '%.4f' % c1,
    '__BODY4__': '%.1f' % body['c4'], '__RG4__': '%.1f' % RG['c4'],
    '__EX4__': '%.1f' % ex['c4'], '__POP4__': '%.1f' % pop['c4'],
    '__PL4__': '%.3f' % (pop['c4'] / AL['c4']),
    '__BODY5__': '%.1f' % body['c5'], '__RG5__': '%.1f' % RG['c5'],
    '__EX5__': '%.1f' % ex['c5'], '__POP5__': '%.1f' % pop['c5'],
    '__PL5__': '%.3f' % (pop['c5'] / AL['c5']),
    '__PLR__': '%.3f' % (pop['c5'] / pop['c4']),
    '__C1RAT__': '%.2f' % (c1 / DENSE), '__C073__': '%.2f' % (c0 / 73.0),
    '__TBL__': TBL,
    '__FIX1__': '%+.2f' % A4, '__FIXD__': '%.2f' % (3.09 - A4),
    '__C4LANE__': '%.1f' % (NOPS * c1 * AL['c4']),
    '__C5LANE__': '%.1f' % C5LANE,
    '__C4FL__': '%.1f' % ACEIL, '__C5FL__': '%.1f' % (C5LANE + RG['c5']),
    '__TB4__': '%.1f' % tbb['c4'], '__TB5__': '%.1f' % tbb['c5'],
    '__UCEIL__': '%.1f' % UCEIL, '__SCEIL__': '%.2f' % SCEIL, '__DMEIL__': '%+.2f' % DMEIL,
    '__NEEDA__': '%.2f' % NEEDA, '__NEEDAD__': '%.0f' % (100.0 * (NEEDA / 8.0 - 1.0)),
    '__NEED5__': '%.2f' % NEED5, '__NEED5D__': '%.0f' % (100.0 * (NEED5 / 2.0 - 1.0)),
    '__A5__': '%+.2f' % A5, '__B5__': '%+.2f' % B5,
}

DOC = '''# QT4EX —— `Exact` 的单价拆成「固定项 + 每 lane 项」，以及 `T` 铺 lane 的适用性证明

> 第 10 轮，2026-11-26。`[源码逐行]` + `[两点拟合 · 仅作敏感度]`。
> 两条结论：① round 9 的 `T=4 ⇒ +3.09` 是**未被检验的上端**，真区间 `__B4__ … __A4__`；
> ② `T` 铺 lane 在 `RadiusCellExact` 里的**前提已经天然成立**（读源码确认），不需要任何新布局。

## 0. 一句话

`Exact` 的单价随 `al` 变大而**每 lane 下降**（`0.448 → 0.309`）⇒ 它有固定项；两点解出
`price = __C0__ + __C1__·al`。用这个拆分的下端，`T=4` 在 c4 只值 `__B4__`（不是 `+3.09`），
且 `T → ∞` 的天花板是 `__DMEIL__`。**同一组数据里，`Exact` 的内层循环形状本来就是 `T` 铺 lane 想要的形状。**

## 1. 两个已测点

| 格 | `al` | 机身 cyc/查询 | `Rows+Group` | `Exact` cyc/查询 | `Exact` cyc/op | 每 lane |
|---|---|---|---|---|---|---|
| c4 | 504 | __BODY4__ | __RG4__ | __EX4__ | __POP4__ | **__PL4__** |
| c5 | 1610 | __BODY5__ | __RG5__ | __EX5__ | __POP5__ | **__PL5__** |

⇒ 每 lane 价 `__PL4__ → __PL5__`（稠密律 `0.156`）⇒ **随 `al` 上升而下降 = 存在固定项。**

## 2. floor 律在 `Exact` 上被这两点直接反驳

`max(73, 0.036·al)` 在 `al = 504` 与 `al = 1610` **都给 73**（两点都在膝下），比值应当是 `1.00`。
实测 `__POP5__ / __POP4__ = __PLR__`。**⇒ floor 律完全解释不了 `Exact`。**

⇒ 两点解：`c1 = (__POP5__ − __POP4__)/(1610 − 504) = **__C1__ cycle/lane**`（稠密律的 `__C1RAT__` 倍）；
`c0 = __POP4__ − __C1__×504 = **__C0__ cycle/op**`（算子地板 73 的 `__C073__` 倍）。

⚠️ **两个点、两个参数 ⇒ 在这两点上必然精确、在两点之外零预测力。**
`c0`/`c1` 各自都可能只是混淆项（c4 与 c5 的 `n`、`nq`、`poolcount` 分布、双峰 `al` 全不同）。
⇒ **下文的用法是「敏感度的两端」，不是「预测」。**

## 3. `T=4` 的真区间，以及 round 9 的 `+3.09` 为什么偏高

一条 op 覆盖 `T·al` lanes 服务 `T` 条查询 ⇒ 每查询人均 `= c0/T + c1·al`；总价 `= 7·(c0/T + c1·al)`。

| `T` | 世界 | `Exact`/T | 机身 | µs | 分 | Δ均分 |
|---|---|---|---|---|---|---|
__TBL__

⇒ **c4 的 `T=4` 落在 `__B4__`（世界 B）与 `__A4__`（世界 A）之间。**

**round 9 的 `+3.09` 有两处独立偏高：**
1. 它把**整个机身**除以 `T`，包括 `Rows+Group`（`__RG4__` cycle/查询）—— 那两块不在 `Exact` 里、`T` 触达不到。
   只修这一条：`+3.09 → __FIX1__`（差 `__FIXD__`）。
2. 它假设摊宽后单价不变（等价于 `c1 = 0`）—— 本轮 §2 说明这是两端的其中一端。

## 4. `T` 的天花板

`T → ∞` 时下界 `= 7·c1·al`，与 `c0` 无关。用拟合的 `c1`：

| 格 | `7·c1·al` | `Rows+Group` | 机身下界 | `tbest` 预算 | 够不够 |
|---|---|---|---|---|---|
| c4 | __C4LANE__ | __RG4__ | **__C4FL__** | __TB4__ | **不够** |
| c5 | __C5LANE__ | __RG5__ | **__C5FL__** | __TB5__ | **不够** |

⇒ c4 的 `T` 天花板：`__C4FL__` cycle/查询 ⇒ `__UCEIL__ µs` ⇒ `__SCEIL__ 分` ⇒ **均分封顶 `__DMEIL__`**。
⇒ ⇒ **`T` 铺 lane 单独永远到不了 `tbest`**（下界 `__C4FL__` > 预算 `__TB4__`）。越过它必须让 `c1` 本身下降。

## 5. `T_max = 4` 里的那个「4」不是界

`AGENTS §0.7(9)(a)` 写 `T_max = min(4, 4096 // al)`。溯源到 `v1370`：

- `#define QT4I_TMAX 4`（L70–71）= **默认配置值**，不是容量推导。
- L68 注释写明依据是「价格律 `T·al <= 2028` 的膝点（`5×448×0.036 = 80.6 > 73`）」
  ⇒ 那个 4 = `2028/448 = 4.5` 取整，而 `2028` 是 **floor 律的拐点**。

⇒ 但 §2 已证 floor 律对 `Exact` 没有裁判权 ⇒ **`Exact` 上的 `T` 上限只剩 UB 容量 `4096 // al`。**

| 格 | `al` | UB 界 `4096//al` | 项目里一直用的 `min(4,·)` |
|---|---|---|---|
| c4 | 504 | **8** | 4 |
| c5 | 1610 | **2** | 2 |

⇒ c4 从 4 放宽到 **8**。c5 的高 `al` 峰仍是 2，但其 `al = 552` 峰是 **7**。

## 6. 世界 A 要打平 `tbest` 需要多少 `T`

| 格 | 需要 `T ≥` | 真界 | 判定 |
|---|---|---|---|
| c4 | **__NEEDA__** | 8 | **差 __NEEDAD__%** |
| c5 | **__NEED5__** | 2 | **差 __NEED5D__%** |

⇒ **c4 在世界 A 里只差一点点就到 `tbest`；c5 全世界都差得远（除非能把它钉在 `al = 552` 峰）。**

## 7. ★★ `T` 铺 lane 的前提在 `Exact` 里已经天然成立（源码逐行）

`RadiusCellGroup` L1678 调用 `RadiusCellExact<DD>(a,u,epoch,first,nq,used)`
⇒ 传进去的是**整组的 `nq` 条查询** + **共享的候选表 `used`**。而 `Exact` 内层：

| 行 | 内容 | 含义 |
|---|---|---|
| L1529 | `const int al = (used+63)&~63;` | **`al` 由共享候选表导出，不是逐查询的** |
| L1531 | `for (int q=0; q<nq; ++q)` | **循环本来就在跑整组查询** |
| L1537 | `Adds(v, u.packed(d), -u.ys.GetValue(d*512+q), al)` | **唯一逐查询的东西是一个标量** |

⇒ ⇒ **`T` 铺 lane 只需把 `q++` 改成 `q+=T`、把 `tpAl = T·al` 铺开、把那个标量铺成向量。**
不需要新数据布局、不需要点重排、不碰 `Rows`/`Group`。

摊宽覆盖（`D=2`，7 条 op）：

| op | 摊宽 | 理由 |
|---|---|---|
| `Adds(dx)` `Adds(dy)` | ✅ | 换 `Sub(xTiled, ysTiled_t, tpAl)`；`ysTiled` 由 `T·DD` 个标量铺出 |
| `Mul(dx²)` `Mul(dy²)` `Add(d²)` | ✅ | 纯 lane 运算，直接换 `tpAl` |
| `CompareScalar` | ✅ | 覆盖 `tpAl` 的掩码是**连续位串** ⇒ 段 `t` 的掩码 = 基址 + `t·al/8` 字节切片 |
| `GatherMask` | ❌ | 输出必须是**逐查询压实**的命中表 |

⇒ **6/7 可摊宽**（比 round 9 多一条：`CompareScalar`）。

**仍然逐查询、摊不掉的三项：** `GatherMask`（1 条/查询，若 `c1` 真来自它就是世界 B 的根因）·
写回 `p0 = &a.o0[i*a.k]`（L1557–1558，`T` 次而不是 1 次；第 8 轮的连续性墙**不受影响**，因为这里不需要合并写）·
`nh` 的标量回读（写回门的判据）。
**但 L1548–1549 那两次 `PIPE_ALL` 可以一组只付一次 ⇒ 每查询 `2/T`。**

## 8. 一条必须同时成立的附条件

`T` 组要求组内至少 `T` 条查询。c4 的 `nq_cell = 322`（`nc=80`）⇒ 组内 `nq` 通常很大，
尾部不足 `T` 条时退回逐查询 ⇒ **尾税可忽略，不存在 `v1290-qtile8` 那种「门恒假」的风险。**
⇒ `v1370`（装错臂）与 `v1290`（门恒假）两条死因在 cells 臂上**都不成立**。

## 9. 判据（若发这一炮）

- **预登记区间**：c4 均分落在 `__B4__ ~ __A4__` 之间。
- **世界判定**：c4 接近 `__A4__` 上端 ⇒ 世界 A（延迟为主）⇒ 立刻扫 `T=8`；
  接近 `__B4__` 下端 ⇒ 世界 B（每 lane 为主）⇒ `T` 这条路当轮封，改攻 `c1` / `GatherMask`。
- **落在区间外** ⇒ 模型缺第三项，**不许把偏差解释成噪声**。
- **同向性检查**：c5 应给出 `__B5__ ~ __A5__`；c1/c7（grid 臂）**必须不动**。
- 1.5× 目标本身**不由这一炮达成**（即便世界 A 也要 `T=8` 才勉强打平 c4）。

## 10. 不许做的

1. **不许把 `c0 = __C0__` / `c1 = __C1__` 当测量值引用。** 它们是两点拟合，只配当敏感度端点。
2. **不许再用 floor 律给 `Exact` 定价。** 本轮两点直接反驳（律给 73/73，实测 __POP4__/__POP5__）。
3. **不许把 `T_max = 4` 当物理界。** 它是 `2028/448` 的产物，而 `2028` 属于一条不适用本函数的价律。
4. **不许把 `GatherMask` 从 `Exact` 里换成标量位扫来提速**（`v653-bitscan` 已判不快）；换它只能用来**证伪 `c1` 的来源**。
'''

for k, v in D.items():
    assert k in DOC, k
    DOC = DOC.replace(k, v)
assert '__' not in DOC.replace('__init__', ''), [l for l in DOC.split('\n') if '__' in l]

io.open('build/cb01/root/QT4EX.md', 'w', encoding='utf-8', newline='\n').write(DOC)
print('WROTE QT4EX.md  bytes=%d  lines=%d' % (len(DOC.encode('utf-8')), DOC.count('\n')))
print('c0=%.1f c1=%.4f  A4=%+.2f B4=%+.2f  A5=%+.2f B5=%+.2f  ceil_dm=%+.2f'
      % (c0, c1, A4, B4, A5, B5, DMEIL))
