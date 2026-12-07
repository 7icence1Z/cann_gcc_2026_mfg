# ARCH_FINDING_1126 —— c4 的 21% 是「查询坐标被重复载入 80 遍」

> root 亲读 `v940-c2vec/op_kernel/radius.cpp` L1489–L1524 与 L1736–L1767 之后得出的结构结论。
> **不是任何 agent 的转述。** 逐字摘录都在下面，行号可当场复核。

## 1 源码事实（逐字）

`RadiusQueryCells` 的外三层循环（L1751–L1764）：

```cpp
L1751  for (int cell=0; cell<nc; ++cell) {
L1752      int64_t ticket=(int64_t)cell*a.m/nc;
L1753      if (ticket<qs0 || ticket>=qs1) { continue; }
L1754      int bin[3]={cell%width[0], (cell/width[0])%width[1],cell/(width[0]*width[1])};
L1757      for (int64_t epoch=0; epoch<a.m; epoch+=65536) {
L1758          int length=a.m-epoch<65536 ? (int)(a.m-epoch) : 65536;
L1759          int size=RadiusCellRows<DD,FP16>(a,u,epoch,length,bin,width,cuts);
L1760          for (int first=0; first<size; first+=512) {
L1761              RadiusCellGroup<DD,FP16>(a,u,epoch,first,size-first<512 ? size-first : 512);
L1762          }
L1763      }
L1764  }
```

`RadiusCellRows` 的内循环（L1493–L1522）：

```cpp
L1493  int found = 0;
L1494  for (int st=0; st<length; st+=u.slab) {
L1495      int len = length-st < u.slab ? length-st : u.slab;
L1496      int al = (len+63)&~63;
L1497      RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len);          // ← 2 次 Gather，2048 lane
L1498      for (int d=0; d<DD; ++d) {
L1499          if (bin[d]) { CompareScalar(...LT, cuts[d][bin[d]],     al); }
L1500          if (bin[d]+1<width[d]) { CompareScalar(...LT, cuts[d][bin[d]+1], al); }
L1501      }
L1509      for (int w=0; w<(len+63)/64; ++w) {                       // ← 32 字
L1512          bits &= ~(uint64_t)u.cut(2*d  ).ReinterpretCast<int64_t>().GetValue(w);
L1513          bits &=  (uint64_t)u.cut(2*d+1).ReinterpretCast<int64_t>().GetValue(w);
L1515          words64.SetValue(w,(int64_t)bits);
L1516      }
L1519      GatherMask(u.hits, u.stride.ReinterpretCast<int32_t>(), words, true, (uint32_t)len, {1,1,0,0}, count);
L1521      for (int j=0; j<(int)count; ++j) { u.rows.SetValue(found++, st + u.hits.GetValue(j)/(4*DD)); }
L1522  }
L1523  return found;
```

**⇒ 两个数当场定死**：
- `length = a.m`（c4 的 `m = 25 757 < 65 536` ⇒ **`epoch` 只跑 1 轮**，`length = 25 757`）；
- 每条 cell 都要把 `length` 按 `u.slab = 2 048` 走完 ⇒ **每条 cell 13 个 slab**。

## 2 频率：这不是「每查询」，是「每条 cell × 13 slab」，而 cell 有 80 条

| 量 | 值 | 依据 |
|---|---|---|
| c4 的 `nc` | **80** | L1701 `nc = (a.n > 32768) ? 40 : 80`，c4 `n ≈ 20 032 < 32 768` ⇒ 80 |
| 每核分到几条 cell | **2** | `nc/blockDim = 80/40` |
| 每 cell 的 `RadiusCellRows` 调用 | **1**（`epoch` 只 1 轮） | `m < 65 536` |
| 每次调用的 slab 数 | **13** = `⌈25 757/2 048⌉` | L1494 |
| 全核总 slab 载入次数 | `80 × 13 = ` **1 040** | — |
| **去重后需要几次** | **13**（每查询点只需载一次） | — |
| **冗余倍数** | **80×** | — |

## 3 定价（单价全部取自本仓实测常数）

**`RadiusCellLoad` 的价**：D=2 ⇒ 2 次 `Gather`，各 2 048 lane。`Gather = 1.19 cycle/element`（已定死）⇒ `2 × 2 048 × 1.19 = ` **4 874 cycle/slab**。

**`RadiusCellRows` 每次 slab 的全价**：

| 项 | 价 | 说明 |
|---|---|---|
| `RadiusCellLoad`（2 × `Gather` 2048） | **4 874** | 占这一 slab 的 84% |
| `CompareScalar` × 最多 4（al = 2 048） | **295** | `max(73, 0.036·2048) = 73.7` 各 |
| SWAR 掩码合并 32 字 × (4 次 int64 `GetValue` + 1 次 `SetValue`) | **1 184** | `32 × 5 × 7.4` |
| `GatherMask`（2 048 lane） | ≥ 73 | 单价未定（18 vs 73），取下界 |
| 逐命中 `rows.SetValue` + `hits.GetValue` | **≈ 2 412** | 每 slab 约 163 条属于本 cell 的查询 × 2 × 7.4 |
| 2 道 `PIPE_ALL` | 2 | ≈ 1.04 各 |
| **小计** | **≈ 8 765/slab** | |

**⇒ 每核 `RadiusCellRows` = `1 040/40 slab × 8 765 = ` 227 750 cycle。**
**⇒ 占 c4 全核预算**（`585 µs × 1.803 GHz = 1 055 600 cycle/核`）**的 21.6%。**

其中**纯冗余的部分**（`RadiusCellLoad` 那 4 874/slab）：`1 040/40 × 4 874 = ` **126 724 cycle/核 = 12.0%**。
去重后只需 13 slab 的载入（分摊到 40 核可忽略）⇒ **11.7% 的整格时间是在重复读同一批查询点坐标。**

## 4 这解释了残差的哪一部分

`FACTS §60.5` 列的 c4 残差 505~633 里，块⑤ `RadiusCellRows` 原本只估了 **87~208 cycle/查询**。
按本节口径重算是 **227 750 / 25 757 = 8.8 cycle/查询**……**不对，方向反了**：

⚠️ 上面 227 750 是**每核**的量，而 25 757 条查询是**全核合计**。正确的每查询摊销必须两边同口径：

```
每核 227 750 cycle，40 核 ⇒ 全核 9 110 000 cycle
9 110 000 / 25 757 条查询 = 353.7 cycle/查询
```

**⇒ 块⑤ 的真实价是 353.7 cycle/查询，不是 87~208。**（`FACTS §60.2` 的 87~208 低估了 1.7~4 倍，原因是把「每 cell 的 slab 数」按 10 算了、且没有乘 `nc`。）

**这就是那 505~633 残差的主要归属。** 353.7 进去之后：

| 项 | cycle/查询 |
|---|---|
| 块① 前导 | 146 |
| 块② 点扫描（10 slab/格，÷322） | 57 |
| 块③ `RadiusCellExact` 7 op | 511 |
| 块③ 逐命中 GM 存 | 49 |
| 块④ 循环控制 | 108 |
| **块⑤ `RadiusCellRows`（本节重算）** | **353.7** |
| **合计** | **1 224.7** |
| 对 `wfloor` 的静态总量 1 632.5 | 剩 **407.8（25.0%）** |

**⇒ 残差从 505~633 缩到 ≈408，且最大的一块不再是「未知」而是被点名的 `RadiusCellRows`。**

**★ 纪律提醒（我自己今天犯过的错）**：这一节的分母同时写了「几条查询」和「几次 cell 访问」——这是
`AGENTS §0.7`(e) 要求的。`353.7 = 9 110 000 / 25 757`，分子里含 `80 cell × 13 slab`。**只写一个分母必错。**

## 5 由此得到的架构结论（不是结论，是待验的设计方向）

**现在的结构**是 `for cell: 扫全部 m 条查询 → 挑出本格的 ~322 条 → 对它们跑 Exact`。
⇒ 查询点坐标被读 **80 遍**，掩码合并被做 **80 遍**，`rows` 的 SetValue 也被做 **80 遍**。

**工作量为 `O(m · nc)`，而问题本身是 `O(m + n)`。**

三条可能的改法（**都还没验，都受 `workspace = 0` 的硬约束卡着**）：

1. **一次桶排查询**：对全部 m 条查询算一次 cell id（13 slab），counting-sort 出每格的查询表。
   `size` 由直方图直接给出 ⇒ 顺带解决 L1759「`size` 必须先于 `Group` 循环知道」这个契约障碍。
   容量：`m` 个 int16 = 51 KB，或 uint8（80 格）= 25 KB ⇒ **UB 放得下**。
   ⚠️ 但**不能只在 UB 里做**：一格一格的 Exact 要跨 slab 反复用这张表，而表只有一份 ⇒ 表必须常驻 UB，
   而 Exact 的 `dist`/`term`/`work` 各要 4 096 float。**192 KB 够不够要精算。**
2. **点也桶排一次**：块② 现在是「每 cell 扫全部 n 点」（`10 slab × 80 cell = 800` 次 slab 载入，
   每次 4 874 ⇒ 97 k/核 ≈ 9.2%）。点桶排后块② 从「扫 n」变成「读本格那 ~630 个」⇒ 理论上降到 1/32。
   ⚠️ 但**点了桶排的结果存哪里？`workspace = 0` ⇒ 没有 GM 暂存区。** 这是这条路的真正死结。
3. **提高每核 cell 数**：`RadiusCellLoad` 的冗余倍数 = 每核 cell 数。每核 2 条 ⇒ 2×；
   若改成每核 20 条、只用 4 个核，冗余降到 20×但并行度掉到 1/10 —— **净负**。所以第 3 条不通，
   真正要的是「一次载入、跨 cell 复用同一份 UB 里的点坐标」，而那要求一个核的 cell 数够多才能摊薄。

## 6 需要谁来验

- **`RadiusCellRows` 的 353.7 必须先被独立复核**（我给的是逐项定价，不是测量）。
  复核的关键是 `GatherMask`（2 048 lane）的单价——我用的是下界 73，若真是 18，小计从 8 765 降到 8 710，影响 < 1%。
  ⇒ **这一节的结论对 `GatherMask` 单价不敏感**，这是它比 §60 那套账更结实的地方。
- 第二条（点桶排）在 `workspace = 0` 下是否真的无解，是本轮最值得问的问题。
- 第一条的 UB 容量精算（表格 + `dist`/`term`/`work` 共存）。

---
写完时间：2026-11-26 07:5x。作者：root。**任何引用都必须连 §4 的「分母同口径」一起引，否则会重复今天已经犯过三次的错。**
