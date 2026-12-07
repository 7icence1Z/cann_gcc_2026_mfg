# -*- coding: utf-8 -*-
"""第 9 轮：`v1370-us4qt` 尸检 —— `T` 铺 lane 从未在它唯一值钱的臂上试过。"""
import io, math

F_CLK = 1803.0
DENSE = 0.156
P_OP = 73.0
T0 = 3.547
LN15 = math.log(1.5)


def sc(us, tb):
    if us <= tb:
        return 100.0
    return 100.0 / (1.0 + math.log(us / tb) / LN15)


DOC = '''# QT4 —— `v1370-us4qt` 尸检：`T` 铺 lane 从未在它唯一值钱的地方被实现过

> 第 9 轮，2026-11-26。`[源码逐行]` + `[本地推导]`。读的是 `ops/radius/v1370-us4qt/op_kernel/radius.cpp`
> L1255–L1370，与基线 `v940-c2vec` L1527–1615（`RadiusCellExact`）。
> **本文件不改写任何历史读数，只回答一个问题：`v1370` 判负 `−1.501`，否定的是「`T` 铺 lane」这个机制，
> 还是「`T` 铺 lane 装在 grid 臂 + 只摊宽 7 条里的 3 条」这个具体实现？**

## 0. 一句话

`v1370` 的打包代码在 **L1255**，所在函数是 **grid 臂的 `RadiusGridScan`**（带 `segGate`/`qfl`/`LV_MK`）。
cells 臂的 `RadiusCellExact`（L1716 `Adds(v, u.packed(d), -u.ys.GetValue(...), al)`）**逐字未动**。
而 c4/c5 走 cells 臂 ⇒ **`T` 铺 lane 从未在 `Exact` 上执行过一次。**
更糟：即使在 grid 臂，7 条 op 里也只有 **3 条**被摊宽。

## 1. 逐行证据

### 1.1 `v1370` 的打包块在 grid 臂

- L1262 闸①：`!segGate` —— `segGate`、`qfl`、`LV_MK`、`oD2`/`oTT` 都是 `RadiusGridScan` 的局部符号。
- L1250 的注释自己写明它参照的是「CompareScalar 用补齐后的 `numBatchPointsAlignedX`」——
  **那是 grid 臂的 `RadiusGridScan` 形态**，cells 臂没有 `numBatchPointsAlignedX`。
- cells 臂同一份包里 L1716 与 L1725 的 `Adds`/`GatherMask` 仍是**逐查询 `al`**。

### 1.2 五条闸里哪几条会把 cells 三格挡在外面

| 闸 | 源码 | c4（`al=504`） | c5（`al=1610`） | c5（`al=552` 峰） |
|---|---|---|---|---|
| ① `!segGate` | L1262 | 无 `segGate` 概念 | — | — |
| ② `T' >= 2` | L1263 | ✓ | ✓ | ✓ |
| ③ `T'*al <= 2028` | L1271 `cAl = 2028/al` | `4×504=2016` ✓ | `2028/1610=1` ⇒ **T'=1，不打包** | `2028/552=3` ✓ |
| ④ `T'*al <= NB` | L1272 | `2016 ≤ 2048` ✓ | — | — |
| ⑤ `T'*qtMSK <= LV_MK` | L1273 | 待查 | — | — |

⇒ **③ 是 `2028`，而真界是 `T_max = min(4, 4096 // al)`（`AGENTS §0.7(9)(a)`）。**
对 c5 两者不一致：闸给 `1`，真界给 `2`。**照抄 `v1370` 的闸会把 c5 永久关掉。**

### 1.3 只摊宽了 3 条（这才是 `−1.501` 的主因）

| `Exact` 的 op | `v1370` 的对应行 | 覆盖宽度 | 摊宽 |
|---|---|---|---|
| `Adds(dx)` ×`DD` | L1312 / L1321 / L1330 `Adds(d2s, c0, -yt0, al)`，**每查询一条** | `al` | ❌ |
| `Mul(dx²)` ×`DD` | L1316 / L1323 `Mul(d2P, d2P, d2P, tpAl)` | `T'·al` | ✅ |
| `Add(d²)` | L1324 `Add(d2P, d2P, ttP, tpAl)` | `T'·al` | ✅ |
| `CompareScalar` | L1343 `CompareScalar(mkt, d2s, …, al)`，**每查询一条** | `al` | ❌ |
| `GatherMask` | L1364 起，**每查询一次** | `al` | ❌ |

**⇒ 原因（L1306 的注释自己承认）：**
「`Adds` 的 lane 数仍是 `al`（与基线逐 op 相同），只有 `Mul` / `Add` 变宽 ⇒ 省下来的是**依赖链深度**，不是 lane 数。」

**⇒ 而 `Adds` 摊不宽的原因不是成本，是「每查询一个不同的标量」：**
`Adds(x, x, -y_t)` 只能减**一个**标量。要摊宽必须换成 `Sub(xTiled, ysTiled)`，
其中 `ysTiled` 是按 `T` 段铺开的查询坐标向量（`u.ys` 里本来就有 `d*512+q`，铺开是一次 `DataCopy` 或一条 `Adds`）。
**⇒ 这一步是本包没做的那一步，也是整条路上最便宜的一步。**

## 2. 为什么「摊宽」在 c4 上应该有效——价格律的形状

`po = max(73, 0.036·al)`，膝点 `2028`。

| 情形 | `al` | 单 op 价 | `T=4` 打包后 `tpAl` | 打包后单 op 价 | 4 条查询的总价 |
|---|---|---|---|---|---|
| 膝下打包 | `504` | `73` | `2016` | **`73`** | **`73`**（不是 `4×73`） |
| 越膝打包 | `2048` | `73.7` | `8192` | `295` | `295`（比不打包还差） |

⇒ **c4 的 `al = 504` 恰好在膝下，`4×504 = 2016 < 2028` ⇒ 打包后单 op 仍是 `73`，**
**服务 4 条查询 ⇒ 每条查询的 floor 价 `73 → 18.25`。这正是 `v1370` 选择「只摊 `Mul`/`Add`」的理论依据，
但它忘了 floor 是每条 op 收一次的，`Adds` 和 `CompareScalar` 同样在收。**

## 3. 我们实测的 `227 cycle/op` 是什么

Round 7 反解出 `Exact = 1591 cycle/查询`、7 条 op ⇒ `227 cycle/op`，是 floor `73` 的 **3.1 倍**。
`227 / 73 = 3.11`。**⇒ 最简解释：`Exact` 的每查询花费 = 关键路径上的 3 层 floor 延迟。**

依赖链：`Adds(dx), Adds(dy)`（并行）→ `Mul(·²), Mul(·²)`（并行）→ `Add(d²)` → `CompareScalar` → `GatherMask`
⇒ 关键路径 **5 层**；加上 L1548–1549 **两次 `PipeBarrier<PIPE_ALL>()`** 的全流水排空。

**⇒ 若 227 是延迟而非吞吐，`T` 铺 lane 把 `T` 条查询塞进同一层链 ⇒ 每层只付一次 ⇒ 理论 `T` 倍。**
**⇒ 若 227 是吞吐（即真实的 lane 数远大于 504，约 `227/0.036 = 6306`），打包会按比例变贵 ⇒ 亏损。**
**⇒ 这两种解释给出方向相反的预测 ⇒ `T` 打包本身就是它们的**判别实验**，而不只是一条优化。**

## 4. 投影（区间，不是预测）

| 情形 | 摊宽覆盖 | c4 µs | c4 分 | Δ单格 | Δ均分 |
|---|---|---|---|---|---|
__TBL__

- `T = min(4, 4096 // 504) = 4`（c4）；`T = min(4, 4096 // 1610) = 2`（c5 高 `al` 峰）；`T = 4`（c5 的 `al=552` 峰）。
- **c5 按 `T=2` 全摊宽：`266.638 → 约 __C5US__ µs` ⇒ 单格 `__C5D__` ⇒ 均分 `__C5DM__`。**
- **⚠️ 三个假设，每一个都可能不成立：** ① `227` 是延迟；② `Exact` 的 7 条 op 都能宽化；
  ③ `GatherMask` 仍每查询一次（它的 `selectCnt` 是逐查询的，合并后拿不到分段边界）。
  **⇒ 这是区间，判据写成「c4 与 c5 同向、c1/c7 不动」；任何一格反向即机制被否定。**

## 5. 结论：`v1370` 的 `−1.501` 否定的是什么

| 它否定了 | 它没否定 |
|---|---|
| 在 grid 臂上只摊宽 3/7 条 op（那里的算术本来就 `≈0`，`v637-gmfloor` 已证） | `T` 铺 lane 在 cells 臂 `Exact` 上（占机身 97%）的有效性 |
| 用 `2028` 当 lane 上限（真界 `4096//al`） | `Adds → Sub + 铺 ys` 之后 6/7 条摊宽 |
| 每查询 `CompareScalar` 后即取 `GatherMask` | 打包是否能摊掉那两次 `PIPE_ALL` 排空 |

⇒ **「`v1370` 判负」不能推出「`T` 铺 lane 无效」。它在唯一值钱的地方一次也没跑过。**
⇒ 这正是 `AGENTS` 反复记录的同一个错误类：**一个正确的判决，理由装错了位置。**
'''

us_c4 = 584.988
body = 1628.0
nq4 = 643.9


def c4_us(body_c):
    return body_c * nq4 / F_CLK + T0


rows = []
cur = sc(us_c4, 85.356)
for label, cover in [('现状', 0.0), ('只摊宽 3/7', 3.0 / 7.0), ('摊宽 6/7', 6.0 / 7.0), ('全摊宽 7/7', 1.0)]:
    b = body * (1.0 - cover * 0.75)      # T=4 ⇒ 被覆盖的部分降到 1/4
    u = c4_us(b)
    s = sc(u, 85.356)
    rows.append((label, cover, u, s, s - cur, (s - cur) / 8.0))

c5_full = 3771.0 / 2.0 + 233.0
c5_us = c5_full * 127.5 / F_CLK + T0
c5_s = sc(c5_us, 67.390)
c5_cur = sc(266.638, 67.390)

tbl = '\n'.join('| %s | %s | %.1f | %.2f | %s | %s |'
                % (l, ('—' if c == 0 else '%.0f%%' % (c * 100.0)),
                   u, s, ('—' if c == 0 else '%+.2f' % d),
                   ('—' if c == 0 else '**%+.2f**' % dm))
                for l, c, u, s, d, dm in rows)
DOC = DOC.replace('__TBL__', tbl)
DOC = DOC.replace('__C5US__', '%.1f' % c5_us)
DOC = DOC.replace('__C5D__', '%+.2f' % (c5_s - c5_cur))
DOC = DOC.replace('__C5DM__', '%+.2f' % ((c5_s - c5_cur) / 8.0))
io.open('build/cb01/root/QT4.md', 'w', encoding='utf-8', newline='\n').write(DOC)

print('c4 现状 %.1f µs / %.2f 分（对照表用 %.2f）' % (us_c4, cur, cur))
for l, c, u, s, d, dm in rows:
    print('  %-12s cover=%3.0f%%  %7.1f µs  %6.2f 分  %+6.2f 单格  %+6.2f 均分' % (l, c * 100, u, s, d, dm))
print('c5 T=2 全摊宽   %.1f µs  %.2f 分  %+.2f 单格  %+.2f 均分' % (c5_us, c5_s, c5_s - c5_cur, (c5_s - c5_cur) / 8))
print('WROTE build/cb01/root/QT4.md')
