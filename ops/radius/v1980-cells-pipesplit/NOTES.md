# `v1980-cells-pipesplit` —— 架构 D「管道裂解」：掩码走查搬到标量管道，V→S 从**每查询一次**降到**每批一次**

> sid: **未发**（本机无 NPU、无判题额度 ⇒ 全文所有 µs / 分数结论都是 `[UNVERIFIED-TIMING]`，
> 只有"逐字节等价 + 计数器条数"是本地可证的）。本包由 `lead` 立项，`explore-c4c5-breakthrough` 论证的架构 D。
> 血统（整目录复制，一路没跳代）：
> `ops/radius/v1942-cells-novs` → `v1961-cells-vec` → `v1971-cells-t2` → **`v1977-cells-t2-d3`（本包父，逐字节复制）** → 本包。

## 0. 一句话

父包（及之前所有包）的收尾复核段 `RadiusCellExactFast` 是**逐查询**的：`Duplicate(-1)` → `CompareScalar` →
`GatherMask` 压实 → 标量回读压实计数 → 逐命中标量取出 → 标量 GM 写回。其中 `GatherMask` 之后必须
`SetFlag<V_S>`/`WaitFlag` 才能读计数 ⇒ **每条查询一次 V↔S 往返**，这就是 `AGENTS.md` §0.1 认定的四格共因。

本包把这条链**从向量管道整体搬走**：

1. 向量侧只剩「距离」+ **整批一次** `CompareScalar`（`tt = rem*al <= 4096` lane 覆盖 `Tb` 条查询）；
2. 掩码**不再压实**（删掉 `GatherMask`）、不再造 `Duplicate(-1)`/`Sub` 恒等链、不再读压实计数；
3. 掩码的**逐位走查**（`ctz64` 扫字）+ `packed(3)` 取点号 + 标量 GM 写回，全部在**标量管道**上，
   与下一批的向量段重叠执行（`Tb` 条查询共享一次 V→S ⇒ **V→S 次数 ≈ m/Tb，降一个数量级**）；
4. 掩码缓冲**双缓冲**（`mask0`=`u.mask`、`mask1`=`u.plane(2)` 死区首 512 B）⇒ 批 b 的向量写与批 b-1 的
   标量走查并行，UB **一字节不增**（总占用与父包逐字节相同）。

## 1. 唯一变量（具体到文件与行）

**唯一被改的文件**：`ops/radius/v1980-cells-pipesplit/op_kernel/radius.cpp`。
`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h` **与父包逐字节相同**（md5 见 §7）。

| 区域 | 行 | 内容 |
|---|---|---|
| 新 | **L1681–1695** | `RadiusSplitCtz32`（5 级 `x & -x` 阶梯）+ `RadiusSplitCtz64`（低 32 位 / 高 32 位分流） |
| 新 | **L1697–1761** | 架构 D 的设计注释（位序证明、UB 死区论证、S/V 分工、截断论证） |
| 改 | **L1763–1843** | `RadiusCellExactFast` **整函数重写**（父包 L1789–1860 的 72 行 → 本包 81 行，含注释） |
| 改 | **L1880** | 进入闸 `fastOk`：删掉三条只服务于父包写回形态的门（见 §1.3） |
| 未动 | L1845–1879、L1881–1960… | `RadiusCellGroup` 的 `cleanSinglePass` 记账、`RadiusCellRows`、`RadiusCellLoad`、`RadiusCellExact`（慢路）、`RadiusQueryCells`、`RadiusRunRange` **全未动** |

**一个变量**：`RadiusCellExactFast` 里「一批 `Tb` 条查询的**命中集怎么变成输出行**」——
父包 = 「向量压实 + 逐查询标量取出」，本包 = 「整批掩码 + 标量位走查」。
`fastOk` 的三处删减与 `ctz` 两个小函数都是它的**直接推论**（§1.3 逐条）。

### 1.1 批宽与两级双缓冲

```
const int al = (used + 63) & ~63;      // 64 的倍数（CompareScalar 的 calCount 必须 64 对齐）
int Tb = 4096 / al; if (Tb > 16) Tb = 16; if (Tb < 1) Tb = 1;     // tt = rem*al <= 4096
const int wordsPerQ = al >> 6;         // 每条查询恰好 wordsPerQ 个 int64_t 字（64 lane = 1 字）
```

- `4096` 来自 UB：`u.dist`/`u.term` 各 `capacity = 4096` float（`RadiusCellUB` L1458/L1459）⇒ `tt <= 4096` 是物理上界。
  `Tb` 上限 16 只为压住标量侧的等待长度（`used` 很小时 `Tb` 可以到 64，但那样单批标量走查会独占管道，
  与向量段的重叠反而变差）。
- **所有 `used > 0 && al <= 4096` 都走本路**，含 `Tb == 1`（`al > 2048`）——父包在 `al > 2048` 时
  `Tb == 1` ⇒ `canB == false` ⇒ 整核退回慢路（父包 NOTES §5.1 自己承认这是洞）。本包把洞补上，
  代价只是 `Tb == 1` 时 V→S 与改造前同为 1/查询。
- **双缓冲**：`mask0 = u.mask`（`[152K, 152K+512)`，容量正好 4096 bit）；`mask1 = u.plane(2)` 死区首 512 B
  （`[32K, 32K+512)`）。`plane(d)` 只在 `RadiusCellLoad`（L1510/L1516）与候选建表循环（L1533/L1534 读）里
  被写，收尾调用 `ExactFast` 时那两处**全部结束**，且下一次 slab 载入会整块重写 ⇒ 是死区。
  `u.cut(t)` 在 `152K+512` 之后（L1463–1465），与两块掩码都不冲突。

### 1.2 位序：**抄 `v653-bitscan`，不猜**

`CompareScalar` 写出的是 **LSB-first** 位压缩掩码（`v653-bitscan` 判题 8/8 Pass 确认，`AGENTS.md` §0.7 第 4 条）。
本包的 `RadiusSplitCtz32` 是 `ops/radius/v653-bitscan/op_kernel/radius.cpp` L1460–1469 `RadiusF2Ctz`
的**逐级同构写法**（无内建函数、无 `__builtin_ctz`），

```
word 递增 + 字内 LSB-first  ⟺  lane 递增  ⟺  候选表下标递增  ⟺  父包 `GatherMask` 的压实顺序
```

⇒ 同一查询取到的**前 `K` 个命中与父包逐位相同**（first-K 契约不被改动），这一点由 §3 的 `A==B` 兜住。

### 1.3 `fastOk` 删掉的三条门，逐条理由

父包 L1967–1971：`kkG>0 && kkG<=64 && (kkG&7)==0 && (!a.ignSame || a.r2<1.0e28f) && (o0&31)==0 && (o1&31)==0`。

| 门 | 父包为什么需要 | 本包为什么可以删 |
|---|---|---|
| `(!a.ignSame \|\| a.r2 < 1.0e28f)` | 父包的自剔除走 `Duplicate`+`Adds(qcB, -rowI)` 造出"无穷远"坐标再比距离，靠 `r2 < 1e28` 界住不产生 `inf/NaN` | 本包的自剔除是**纯标量下标比较** `if (a.ignSame && j == qi) continue;`（L1827），一个浮点中间量都不造 |
| `(o0 & 31) == 0` / `(o1 & 31) == 0` | 父包用 `Cast`+`DataCopyPad` **整行向量落盘**，目的基址必须 32 B 对齐 | 本包是逐命中 `p0[cnt] = qi` **标量存**（L1828–1829，与慢路 `RadiusCellExact` 同口径），对基址无对齐要求 |
| **保留**：`kkG>0 && kkG<=64 && (kkG & 7)==0` | `kk` 要装进 `o0tie/o1tie/i32tie/cvtie` 各 512 lane，`kk*8` 字节是 32 B 的整数倍 | **故意保留**：① `RadiusQueryCells` 上游本来就要求 `(a.k & 7) == 0`（本包未动），这条是冗余但零代价的一致性；② 本包的标量走查本身只要求 `kk <= capacity`，但**收尾整行写回**（`writtenAll` 那段，本包未动）仍依赖 `kk <= 64` 的 lane 证据 ⇒ 留一条 fail-closed 门比"证明它其实不需要"便宜 |

### 1.4 标志对账（`AGENTS.md` §4 真机规则：`SetFlag`/`WaitFlag` 必须 1-to-1）

只用了 `HardEvent::V_S` / `HardEvent::S_V` 的 **id 0/1**（cells 臂与 grid 臂互斥，grid 臂用的是 L576/L604、L764/L792、L1152 的 id 0，两者永不并发）。

- **V_S**：`SetFlag` 在批 b 的 `CompareScalar` 之后（L1799，共 `nbat` 次）；`WaitFlag` 在标量段开头（L1806，`b ∈ [1, nbat]`，共 `nbat` 次）⇒ **平衡**。
- **S_V**：`SetFlag` 在批 b-1 的标量段末尾（L1835，共 `nbat` 次）；循环内 `WaitFlag` 在 L1780（`b ∈ [2, nbat-1]`，共 `nbat-2` 次）；
  循环后 L1839–1840 对**用过的两个缓冲各补 1 次** `WaitFlag<HardEvent::S_V>(0/1)` ⇒ `nbat` 次 ⇒ **平衡**。
- 收尾 `PipeBarrier<PIPE_ALL>()`（L1842）与父包 `RadiusCellExact` 同口径，保证标量 GM 存对下一次格组可见。

## 2. 为什么不是已封方向（`AGENTS.md` §0.5 / §0.7）

- **不是"造表/blockDim/屏障/写端攒批/FMA/fp16 打包/三种空间预筛"**：本包没碰造表、没碰 `blockDim`、
  `PipeBarrier` 只增了 3 道（L1792/1794/1795，全部是相邻 UB 读写的纪律 0 要求，不是"换原语"），
  写回仍是"命中先攒进 UB 再落盘"的既有 burst sink（**未改**）。
- **不是 `v1938`（砍 `al`）也不是 `v1961`（去逐查询 V→S）**：它们分别只否掉"价 ∝ lane 数"和"价在那条
  具体 V→S 链上（形态不对）"。本包不动 `al`、也不删 V→S，而是**把 V→S 的粒度从查询改成批**
  ——这正是 `AGENTS.md` §0.1 结尾与 §0.2「每查询 V→S」战线（`q-vs`）指定的动作：
  「把查询铺进向量宽度」。§0.2 明写这条路「不改候选顺序 ⇒ 不碰 first-K 契约」。
- **不是 `v1031-netdel` 那种"净删字节"**：本包净 **−5522 B**，但按 §0.7 第 5 条口径，卖点不是字节，
  而是**每查询净减少的串行操作**：`GatherMask` −1/查询、`Duplicate`+`Sub`+`Adds` 恒等链 −4/查询、
  压压实计数 `GetValue`+`WaitFlag` −1 V→S/查询，代价是掩码字扫描 `wordsPerQ` 次/批（≈ 15.5 cycle/字）。
- **不是 `v1290-qtile8` 那种"机制永不触发"**：§3.2 给出 `bn=40` 下 `Σnq == m` 的逐核计数，
  8/8 用例的**全部** `m` 条查询都走了新路。

## 3. 本地证据（**只证语义与条数，不证时间**）

### 3.1 五道常设门 + 一道预检（全部 PASS）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py v1980-cells-pipesplit` | **PASS 29/29** |
| `build/_suite_cells.py v1980-cells-pipesplit` | **PASS 8/8** |
| `build/_suite_seg.py v1980-cells-pipesplit` | **PASS 13/13** |
| `build/v1032_pc.py v1980-cells-pipesplit 40`（判题拓扑 `bn=40`） | **PASS 8/8** |
| `build/_prefire_check.py ops/radius/v1980-cells-pipesplit --parent=ops/radius/v1942-cells-novs` | **PASS**（0 err / 2 warn） |
| 冻结三文件 md5 | 与父包**逐字节相同**（§7） |

两条 warn 是 `_prefire_check` 的「`S_V(0)` / `S_V(1)` 编号父包里没有，确认不冲突」——
本包只在 cells 臂里用这两个 id，且 §1.4 已对账 1-to-1。

### 3.2 机制真的跑到了吗（`AGENTS.md` §9 第 ⑳ 条：`bn=1` 门禁零覆盖）

`build/v1980_pipesplit/tb_stats.py`：把本包 kernel 复制到 `build/` 下、**只加一行 `fprintf`**（打 `a.q0/a.q1/al/Tb/nq/used`），
按 `bn=40` 跑 8 个 c4/c5 用例。宿主模拟器对每个 `bid` 顺序调用一次核函数，`a.q0/a.q1` 就是该核区间，
按 `(q0,q1)` 分组即还原**每核**的 `Σnq`：

| 用例（`bn=40`） | `used` 范围 | `al` 范围 | `Tb` 直方图 | 核数 | `Σnq` | `m` | 判定 |
|---|---|---|---|---|---|---|---|
| `pp-c4-d2-k64-hi` | 424–616 | 448–640 | 6:1 7:25 8:49 9:5 | 40 | 6000 | 6000 | ok |
| `pp-c4-d2-k64-mid` | 320–776 | 320–832 | 4:1 6:4 7:5 8:4 9:22 10:43 12:1 | 40 | 6000 | 6000 | ok |
| `pp-c4-d2-k64-lo` | 280–544 | 320–576 | 7:6 8:14 10:33 12:27 | 40 | 6000 | 6000 | ok |
| `pp-c4-d2-k32-tail` | 248–608 | 256–640 | 6:1 7:6 8:1 10:20 12:50 16:2 | 40 | 6144 | 6144 | ok |
| `pp-c4-d2-k16-nohit` | 168–440 | 192–448 | 9:2 10:6 12:7 16:65 | 40 | 6144 | 6144 | ok |
| `pp-c5-d3-k64-f16` | 1832–2176 | 1856–2176 | **1:13 2:27** | 40 | 5100 | 5100 | ok |
| `pp-c5-d3-k64-dense` | 2184–3376 | 2240–3392 | **1:40** | 40 | 5100 | 5100 | ok |
| `pp-ign-d2-k16` | 320–792 | 320–832 | 4:1 5:1 6:2 7:12 8:1 9:23 10:38 12:3 | 40 | 20000 | 20000 | ok |

- **8/8 用例 `Σnq == m`、40/40 核全部参与、每核 `Σnq > 0`**（每核 1–3 次格组调用，每核 `Σnq` 92–1013）
  ⇒ 没有任何一核 `ok=0`，也没有任何查询退回慢路。
- **`Tb` 两端都覆盖**：`Tb=1`（`al ∈ [2240,3392]`，40/40 次调用）到 `Tb=16`（`al=192`），
  以及 `Tb ∈ {2,4,5,6,7,8,9,10,12}`；`used` 最大 3376 < `capacity=4096` ⇒ 未触发中途 flush。
- 每核 1–3 次调用也说明 **`nq <= 512` 与 `Tb <= 16` 的组合不会把单批标量走查拉长到失配**。

### 3.3 A/B 对拍 + 向量 op 削减（`build/v1980_pipesplit/test_v1980.py`，8 用例，14.1 s）

`A==B` = 本包**内部**两条路径（新快路 vs 慢路 `RadiusCellExact`）输出逐字节相同；
`base==new` = 与父包 `v1977` 输出逐字节相同。二者 8/8 全 `True`。

| 用例 | `A==B` | `base==new` | `GatherMask` 父→新 | `CompareScalar` 父→新 | 向量 op 父→新 | UB 标量读 父→新 |
|---|---|---|---|---|---|---|
| `pp-c4-d2-k64-hi` | True | True | 8640→**2640** | 7652→2481 | 56932→**27928** | 1592696→318543 |
| `pp-c4-d2-k64-mid` | True | True | 8640→**2640** | 7652→2387 | 56891→**27552** | 1592696→183536 |
| `pp-c4-d2-k64-lo` | True | True | 8640→**2640** | 7652→2337 | 56778→**27352** | 1592696→133234 |
| `pp-c4-d2-k32-tail` | True | True | 8304→**2160** | 7636→2137 | 54256→**25240** | 844416→163053 |
| `pp-c4-d2-k16-nohit` | True | True | 8304→**2160** | 7636→1966 | 53582→**24556** | 451200→85585 |
| `pp-c5-d3-k64-f16` | True | True | 10025→**4925** | 6792→5130 | 84878→**60865** | 1349320→209113 |
| `pp-c5-d3-k64-dense` | True | True | 10294→**5194** | 6792→6739 | 101180→**70788** | 1349320→372878 |
| `pp-ign-d2-k16` | True | True | 23230→**3230** | 23650→6078 | 199204→**65012** | 1468892→606742 |
| **合计** | 8/8 | 8/8 | 86077→**25589**（−70.3%） | 75462→**29255**（−61.2%） | 663701→**329293**（**−50.4%**） | 10241236→**2072684**（−79.8%） |

- c4 三个密度档的 `GatherMask` 差值恒为 **6000 = m**、k32/k16 为 **6144 = m**、c5 两档为 **5100 = m**、
  `ign` 档为 **20000 = m** ⇒ 每条查询正好少一次压实（父包 1 次/查询），与 §3.2 的 `Σnq == m` 互相印证。
- 每查询向量 op：c4-k64 **9.48 → 4.59**（−52%），c5-f16 **16.6 → 11.9**（−28%，`Tb=1..2` 时摊不掉那么多）。
- ⚠️ `get`（UB 标量读）列只作**机制方向**参考，别当时间：父包 `get` 里含逐命中 2 次取下标 + 压实计数回读；
  本包是掩码字读（`wordsPerQ` 次/批）+ 逐命中 1 次 `packed(3)` 读。**shim 的 `GetValue` 价不等于真机价**。

## 4. 预期增益 + 预登记判据

### 4.1 成本模型（只算"每查询净减少的串行操作"）

| 每查询 | 父包 | 本包 |
|---|---|---|
| `Duplicate(-1)` 行填充 | 1 条向量 op（`kk` lane） | **0** |
| `CompareScalar` | 1（`al` lane） | 1 / `Tb`（整批一次） |
| `GatherMask` 压实 | 1 | **0** |
| V→S 往返 | **1** | **1 / `Tb`**（≈ 1/8 在 c4、1/1.5 在 c5） |
| 压实计数 `GetValue` + 逐命中 `GetValue` | 1 + nh | 0 + nh（掩码字 `wordsPerQ` 次/批） |
| 标量 GM 存 | 2·kk（含 `-1` 尾） | 2·kk（**未动**） |

⇒ 省下的是「每查询 1 次 V→S + 1 次压实 + 4~5 条向量 op」，**没动**的是"逐命中 2 次标量 GM 存"。

### 4.2 判题机口径的三种可能（口径必须写清楚，别混）

1. **千域云口径**（`AGENTS.md` §0.1：建候选 26% / 精确复核 18% / 标量写回 56%）⇒ 精确复核段砍半 ⇒ **c4/c5 −9% 上下**；
2. **判题机口径**（`FACTS.md` §23 ④：写回只占 c4 的 2.9%）⇒ 精确复核段是本包的**大头**，砍掉一半以上 ⇒ **−20%~−30%**；
3. 若 V→S 往返在真机上是"每查询 100+ cycle 的硬停顿"（§0.1 末的 `1240 cycle/查询` 结构论）⇒ 靠近 (2)。

### 4.3 预登记判据（**一发定生死**）

基准 = 父包 `v1977-cells-t2-d3` 自己的判题读数（c4 **371 µs** / c5 **214.8 µs**，见父包 NOTES §4；
`tbest` 用 §0.5 的 `94.263 / 67.681`，四步走完：比值 → `÷0.405465` → `+1` → `100÷`）：

| 情形 | c4 | c5 | 均分增量 | 判 |
|---|---|---|---|---|
| −3% | 359.9 | 208.4 | **+0.11** | 噪声级，机制不成立 |
| −6% | 348.7 | 201.9 | **+0.24** | 部分兑现 |
| **−12%** | **326.5** | **189.0** | **+0.51** | **兑现线（≥ +0.5）** |
| −19% | 296.8 | 171.8 | **+0.95** | 超预期 |
| −30% | 259.7 | 150.4 | **+1.68** | 上界（口径 2 全兑现） |

- **兑现**：`c4 <= 326 µs ∧ c5 <= 189 µs`（各 −12%）。
- **作废**：`c4 >= 371 µs ∧ c5 >= 215 µs`（两格都不动）⇒ 说明"每查询 V→S + 压实"在判题机上
  **不是**那段的成本，架构 D 关闭，`q-vs` 战线改走别的形态。
- **只动一格** = 部分兑现，按实际数值重算均分，**不许拿另一格的预期补账**。

## 5. 已知边界（必须一起读，否则会误判）

### 5.1 中途 flush 的组整组退回慢路（fail-closed，不是回归）

`cleanSinglePass == false`（本组曾经中途 flush）时本函数**不执行**，整组走 `RadiusCellExact`
（父包 L1972 起未动），输出逐字节相同、速度 = 父包。c4 上触发条件是「一格候选数 + 新命中 > 4096」
⇒ 命中率 `h >= k` 的稠密 fixture 必然触发（本地 `pp-c4-d2-k64-dense` 那档 `half=4, r=2.0` 就是，
`v1032_pc.py` 已在 `cells-c4like-dense64` 上留过"名实不符"警告，见 `AGENTS.md` §4(d-2)）。
判题 c4/c5 是 `h = 37 < k = 64` 的稀疏数据（§0.0 第 4 条）⇒ 预期不触发。

### 5.2 `used > 4096` 不可能（容量硬界）

`used` 由 `RadiusCellGroup` 用 `capacity = 4096` 卡住，且 `al = (used+63)&~63 <= 4096` 恒成立
⇒ `Tb >= 1 && tt = rem*al <= 4096` 恒成立，UB 不越界（`dist`/`term` 各 4096 float）。

### 5.3 本地模拟器的两个盲点（**不是本包的缺陷，但会误导下一次读数**）

1. **`k = 8` 走不到本路**：`RadiusQueryCells`（本包未动）顶门要求 `(a.o0 & 63) == 0`，本机宿主
   模拟器的 `o0` 缓冲基址在 `k=8` 的 arena 上恰好是 **32 B 对齐**（`k>=16` 是 64 B）⇒ `k=8` 的任何
   本地 c4/c5 形状都**进不了 cells 臂**，本包与父包在那条路上逐字节相同（`Δgmsk = 0` 是"没跑"，不是"跑了没用"）。
   本包 `fastOk` 对 `k=8` 是开着的（`(8 & 7) == 0`），真机 GM 分配口径未被本机证实，`k=8` 的语义覆盖
   由 `_suite_vec` 的 29 用例（走别的臂）承担。⇒ **本地证据里没有 `k=8` 走本路的那条**。
2. **`bn=1` 门禁对"每核工作量"零覆盖**（`AGENTS.md` §9 ⑳）：`_suite_vec/_cells/_seg` 全是 `bn=1`，
   `Tb` 是每核 `used` 决定的旋钮 ⇒ 那三道门对本包的批宽逻辑**没有校验力**。
   本包另跑了 `v1032_pc.py --bn 40`（8/8 PASS）+ §3.2 的 `bn=40` 逐核表。

### 5.4 仍然是 `[UNVERIFIED-TIMING]`

本机无 NPU、无判题额度（`AGENTS.md` §7：`_devlab.py ping` 恒坏、shim 无排序模型）
⇒ §4 的全部 µs/分数都是**推算**，依据是「每查询发射轮数与条数」这条已被 `v1971` 真机兑现过的价律
（父包 NOTES §2）。**唯一用真机读数的部分是 §0.1/§0.2/§23 引用的历史 µs。**
shim **只证语义**：`SetFlag/WaitFlag` 被计成空操作、`GetValue` 不建模周期，
所以"本地全绿"对"真机流水对不对"零信息；`PipeBarrier`/`WaitFlag` 的**位置**是按 `AGENTS.md` §4 规则 2
与父包既定写法摆的，不是靠本地测出来的。

## 6. 复核命令（全部在本机可复现）

```
python -X utf8 -B build/_suite_vec.py    v1980-cells-pipesplit
python -X utf8 -B build/_suite_cells.py  v1980-cells-pipesplit
python -X utf8 -B build/_suite_seg.py    v1980-cells-pipesplit
python -X utf8 -B build/v1032_pc.py      v1980-cells-pipesplit 40
python -X utf8 -B build/_prefire_check.py ops/radius/v1980-cells-pipesplit --parent=ops/radius/v1942-cells-novs
python -X utf8 -B build/v1980_pipesplit/test_v1980.py     # A==B / base==new + 向量 op 削减（8 用例，首跑 ~14 s、之后 ~4 s）
python -X utf8 -B build/v1980_pipesplit/tb_stats.py       # bn=40 逐核 Σnq / ok + al/Tb 直方图（插桩副本，~40 s）
```

重建溯源：`build/v1980_pipesplit/_newblock.cpp`（新块全文）+ `build/v1980_pipesplit/splice.py`
（把新块拼进父包 `[84684, 98658)` 的二进制/LF 拼接脚本，带锚点断言，只可跑一次）。

## 7. 与父包逐字节对照

| 文件 | 父 `v1977-cells-t2-d3` | 本包 | md5 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 175475 B / 2853 LF | **169953 B / 2762 LF** | 父 `eee3e899f0687c7724d09f4acbcafd55` → 本包 **`88016538eb43b10f5fbe5f91ae8f9090`** |
| `op_host/radius.cpp` | 13440 B | **同（逐字节）** | `c281f275527b9b83538cd82513bfc720` |
| `op_kernel/radius_tiling.h` | 1562 B | **同（逐字节）** | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 1146 B | **同（逐字节）** | `c34c69a6ddb6e9922249c51e8a2a1e88` |

全部 **LF-only（`CRLF = 0`，4 个文件都数过）**。kernel 净 **−91 行 / −5522 B**（删掉的
`GatherMask` 压实 + `Duplicate/Sub` 恒等链 + 整行 `Cast/DataCopyPad` 写回，换回逐位走查 + 注释）。
**18 条 `static_assert` 语句一条没动**（md5 里另外 1 处 `static_assert` 匹配是父包一行**注释**，
正好落在被替换的字节区间里 ⇒ 计数 19→18，UB 布局断言未被削弱）。
