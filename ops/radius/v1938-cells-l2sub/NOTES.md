# v1938-cells-l2sub —— 两级 UB 子格层次剪枝（Level-2 In-UB Sub-Cell `GatherMask` 筛选）

> **sid：`未发`**（本包从未提交平台）。本机无 NPU ⇒ 本文件中一切 µs / 分 / 加速比均为
> `[UNVERIFIED]` 模型账，反证条件写在 `build/v1938_l2sub/ANALYSIS.md` §8。

---

## 1. 血统

| 项 | 值 |
|---|---|
| 父包（唯一变量之前的基线） | `ops/radius/v1923-dma-tiling` |
| 父包 `op_kernel/radius.cpp` | `152158 B` · md5 `a703fc4a5167ec9583992d0fe14cefe8` |
| 本包 `op_kernel/radius.cpp` | `162327 B` · md5 `db5f66405928b7cf789cddee2ec9b077` · `+10169 B` · **LF-only（`\r\n` = 0）** |
| 其它三个文件 | 与父包**逐字节相同**（`op_host/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`） |
| 提交面体积 | `162327 < 390 KB` ✅ |
| `workspace_bytes` | **0**（未触碰 `GetWorkspaceSizes`；本包不申请任何 GM scratch） |

本包由 `shutil.copytree` 从父包整目录复制后只改 `op_kernel/radius.cpp` 一个文件。

---

## 2. 唯一变量（具体到文件与行）

**一句话**：`RadiusQueryCells` 的 cells 臂把一整格的候选表交给 `RadiusCellExact` 时，
**先按格内坐标把本格查询切成 `2^DD` 个子格，用每个子格自己那几条查询的真 AABB 做一次保序
`GatherMask` 压实，再让该子格的查询在短表上跑原来的 `Exact`。**

| # | 位置（本包 `op_kernel/radius.cpp`） | 改动 |
|---|---|---|
| 1 | `L1495–1516` `RadiusCellUB` 尾部 | 新增 `subPacked2(d)`（`L1498`）/ `subPacked3(d)`（`L1502`）/ `qord` 三个内联成员；四条 `static_assert`（`L1511–1514`）把它们钉在**既有死区**里 |
| 2 | `L1597–1604`（新增） | `RadiusCellPack<DD,SEL>`：`SEL != 2` 取整格 `packed(d)`，`SEL == 2` 取二级面 |
| 3 | `L1605–1608` `RadiusCellExact` | 模板从 `<int DD>` 变 `<int DD, int SEL>`，尾加 `int qbase = 0`；体内只有一行取查询号（`L1628`）、一行取候选面（`L1634`）、一行取 id 面（`L1643`）按 `SEL` 分派 |
| 4 | `L1742–1853`（新增）`RadiusCellExactL2<DD>` | 分桶 / 子格 AABB / 盒测过滤 / `GatherMask` 计数探针 / 压实 / 短表 `Exact`；含三道 fail-safe 门 |
| 5 | `L1888`、`L1925`（原 `L1727`、`L1764`） | 两处调用点从 `RadiusCellExact<DD>` 改调 `RadiusCellExactL2<DD>`，参数表**完全不变** |

**没有变的东西**（逐条列出来，因为"唯一变量"靠这张表成立）：

- `RadiusCellGroup` 的 slab 扫描、容量溢出处理、中途 reload、`j` 升序累加：**一字未改**；
- `packed / plane / ys / counts / rows / dist / term / work / mask / hits / o0tie / o1tie / idtie` 的语义与布局：**一字未改**；
- 未命中槽位填 `-1`、first-K 截断、`ignore_same_index`、fp16 分支、`!seg` 各臂：**一律未触碰**；
- **没有新增 `a.m` / `a.n` / `k` / `r` 任何形状门**（`FACTS.md §65`：门控里禁止出现 `a.m >= 10000` 一类形状门）；
  新加的两道门是**运行时密度量**（`used < 256`、`nq < 8*S`），对任何 shape 都按同一规则判。

### 2.1 三道 fail-safe 门（都是"压不动就不压"，不改变结果）

| 门 | 条件 | 动作 |
|---|---|---|
| ① 太稀 | `used < 256 \|\| nq < 8*S` | 整格走 `SEL=0`（**原路径，一字不差**） |
| ② 分桶溢出 | 某子格查询数 `> CAPP = 512/S` | 整格走 `SEL=0` |
| ③ 压不动 | `ncs <= 0 \|\| su > SCAP \|\| su >= used` | 该子格走 `SEL=1`（**短表都不建**，直接原路径） |

`SCAP = 1024 (DD=2) / 512 (DD=3)` 是二级面的容量，**同时是越界的唯一防线**。

---

## 3. 为什么它不是已封方向

### 3.1 对 `FACTS.md §63.47.5`「重排/剪枝族全仓关闭，上限 +0.235」

那条结论关的是 **`v1841-c6bin4` 那一路：按空间重排点**（`j` 不再升序 ⇒ first-K 契约破坏 ⇒ WA）。
**本包一个点都不重排**：候选面内容与顺序由 `RadiusCellGroup` 决定，压实走 **`GatherMask`（严格保序）**
⇒ 子表是整表的子序列 ⇒ `nh` / 命中 id 序列 / 写回与整表跑**逐位相同**。

被关闭的是「**改点的顺序**」；本包动的是「**查询的自适应窗口**」。这是同一个词
（"剪枝"）下的另一格，`§63.47.5` 没有覆盖它。

### 3.2 对 `FACTS.md §64.7`（价格律）

`§64.7` 的 `max(73, 0.036·al)` 是**平坦地板律**：它预测 `al` 翻 3.2 倍时一条向量 op 的价**不变**，
于是"把 `al` 从 1610 压到 166"省不出钱。

**这条对 `RadiusCellExact` 已被定量反证**（`FACTS.md §63.62.1`）：

| | `Exact` 每 op cycle | per-lane 价 |
|---|---|---|
| c4，`al = 504` | **225.9** | 0.448 |
| c5，`al = 1610` | **498.2** | 0.309 |
| **比值** | **2.205** | |
| 平坦律预测的比值 | **1.000** | |

平坦律在 `RadiusCellExact` 上差 **2.2 倍**。⇒ 收益来源不是"消掉固定价"（那样 §64.7 是对的），
而是**真的少跑 lane**。

**⚠️ 同时承认**：平坦律对**别的**构件（造表、`CompareScalar` 预筛、`DataCopyPad`）仍然有效；
本包的主张只限 `RadiusCellExact` 这一处，且 §63.62.1 只有**两个**实测点，没有第三个。

### 3.3 与其它已闭线的关系

| 已闭线 | 本包为什么不是它 |
|---|---|
| 块级 AABB 预筛（跳过率恒 0） | 那是**点**的块级盒，查询侧不动；本包是**查询侧**子格盒，且不走"跳过"而走"压实" |
| 一维 F2 桶（`v511-f2cast`） | 那是**建桶改序**；本包不建任何跨格结构，只用格内已有坐标 |
| 标量 qgrid 内层（`v576-qgrid-csr`） | 那是**标量**内层；本包全部向量化 |
| `v1862-us4-qpack` 零增益 | 那是查询打包（不改候选面长度）；本包改的是**候选面长度** |
| `v1508-cellgm` | 它只证明 cells 臂的 `Gather`→`GatherMask` 通路**能跑**；本包是第一次把这个通路用在**格内子格**上 |

---

## 4. 预期增益（`[UNVERIFIED]` 模型账）

模拟脚本 `build/v1938_l2sub/sim_shrink.py`（逐 flush 复现 slab/容量/reload 语义）＋
插桩实测 `build/v1938_l2sub/test_v1938.py`（`bn=40` 判题拓扑）。
详表见 `build/v1938_l2sub/ANALYSIS.md` §2–§3。

| 用例 | `al` | 压后 `sub_al` | 缩减（模拟 / **实测**） | 净省（fit 律） | 机身 | 预期 `t` |
|---|---|---|---|---|---|---|
| **c4**（`r=6.0`，`h≈53`） | 586 | 257 | 56.1% / **61.5%** | **+26.8%** | 1.352× | 548 → **406.9 µs** |
| **c5**（`r=0.126`，`h≈0`） | 1602 | 166 | 89.7% / **91.6%** | **+56.8%** | 2.142× | 223 → **107.6 µs** |

- 单格估分：c4 `17.40 → 19.95（+2.55）`，c5 `25.36 → 46.60（+21.24）`
- **合计均分 `+2.97`**（`tbest` = 79.99 / 67.58，由 `6.6×`/`3.3×` 反解；发炮前必须用
  `build/_read_shot.py` 当场那套重算）
- 若判题机走 task 律（`73+0.156·al`），c4 变 `+1.66` ⇒ 合计 **+2.86**，**仍过门**

### 4.1 预登记判据（**先写死，不许事后改**）

> **判据：fit 律（`§63.63.1` 的 `55.6 + 0.2475·al` 两点连杆）下，c4 与 c5 的净省都必须 ≥ 25%。**

裁决（本机模型账 + 插桩实测）：

- **c5 = +56.8% ⇒ ✅ 过**
- **c4 = +26.8% ⇒ ✅ 过（勉强，只比判据高 1.8 pp）**
- floor 律（`§64.7`）下两格**全负** ⇒ ❌；但 floor 律对 `RadiusCellExact` 已被 §63.62.1 定量反证，
  不采用它当否决依据 —— **这一条留在这里，供复盘时打我们的脸**。

### 4.2 什么读数会打我们的脸（反证条件）

| 风险 | 反证条件 |
|---|---|
| **高** | `Exact` 的 op 价没有 §63.62.1 那么 al-敏感 | 真机 c4 `t > 520 µs`（净省 < 5%）⇒ 整族应当关闭 |
| **高** | 判题 c4 的 `h` 远大于 54 | 模拟翻越点：c4 `h > ~150` 掉到 <25%，`h > ~580` 掉到 13% |
| 中 | `GatherMask` 真机固定价被低估（`§63.24.3` 已证"73 cycle 不是它的转移价"） | 真机 c5 `t > 180 µs`（净省 <20%） |
| 低 | 二级面落点与死区冲撞 | 越界 ⇒ hostsim `CANARY` 先响；已 10 用例 0 响 |

---

## 5. 门禁（本机 `[UNVERIFIED]`：无 NPU）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py v1938-cells-l2sub` | **PASS 29/29** |
| `build/_suite_cells.py v1938-cells-l2sub` | **PASS 8/8** |
| `build/_suite_seg.py v1938-cells-l2sub` | **PASS 13/13** |
| `build/v1032_pc.py v1938-cells-l2sub 40` | **PASS 8/8**（判题拓扑 `bn=40`） |
| `build/_prefire_check.py ops/radius/v1938-cells-l2sub --parent=ops/radius/v1923-dma-tiling` | **PASS**（`0 err / 0 warn`，新增/改动 168 行） |
| `build/v1938_l2sub/test_v1938.py`（专设，`bn=40`，10 用例 × 4 列） | **PASS 10/10** |

### 5.1 ⚠️ 常设门对本包的机制**零覆盖**（AGENTS §9 ⑳）

五道常设门全跑 `bn=1`；且 `_suite_vec` 的 29 个用例 `used` 达不到 `256` ⇒
**本包的二级子格分支在常设门里一次都没进**。所以 29/29 只等于"别处没动"。

真正的证据是 `test_v1938.py` 的插桩列（`A` 标量链 / `B` 本包向量 / `P` 父包向量 / `R` 本包+插桩）：

```
  case             | A==B  B==P  B==R  |  al_bar  sub_al    shr% |  trig  nsub
  c4-r0126-h400    | OK    OK    OK    |   337.9    65.5   80.61 |   200   200
  c4-r20-h200      | OK    OK    OK    |   396.8   104.7   73.61 |   320   320
  c4-r60-h200      | OK    OK    OK    |   584.0   224.7   61.52 |   320   320
  c4-r60-h400      | OK    OK    OK    |   436.0   129.6   70.28 |   320   320
  c4-ultra-h4      | OK    OK    OK    |     0.0     0.0    0.00 |     0    81
  c5-d3-r0126      | OK    OK    OK    |  1620.8   136.6   91.57 |   320   320
  c5-d3-r20        | OK    OK    OK    |  1747.2   168.8   90.34 |   320   320
  c5-d3-ultra-h20  | OK    OK    OK    |   640.0   190.0   70.31 |    16   336
  c5-d3-f16-r0126  | OK    OK    OK    |  1600.0   139.0   91.31 |   320   320
  c4-ign-k16       | OK    OK    OK    |   589.8   233.8   60.36 |   316   316
RESULT: PASS   (0 项不合格 / 共 10 个用例)
```

- **每核 `ok=0/1` 计数**：c4 判题密度 **`40/40`**、c5 判题密度 **`40/40`**
  （`ok=1` 定义 = 该核至少触发一次二级压实）。
  - 唯一不满的档：`c4-r0126-h400`（`h=0.1` 极稀）⇒ **`34/40`**，
    `gate=30/80` 个 flush 因 `used < 256` 走 `SEL=0`。**设计内 fail-safe**：
    那些 flush 的 `al` 只有 ~250，压实的固定价本来就不划算。
  - `c4-ultra-h4`（`half=4`，`al` 顶到 `capacity`）⇒ **`0/40`**：`fnofil=81/81`（`su > SCAP`）全被挡下，
    回退 `SEL=1`，输出与父包**逐字节相同**、`CANARY` 未响 ⇒ 这是**越界保护的反证用例**。
- **`Σnq == m`**：10 个用例全部成立（含 `m = 20000` 的 `ignore_same_index` 档），
  报的是"每核每组 `nq` 之和"，不是总数估算。
- `B == R` 证明**插桩透明**（1 个计数器都没改变输出）。

---

## 6. 与任务说明的两处**有意偏离**（不藏）

1. **盒测不用 `CompareScalar` + `And`，改用 clamp 形算术。**
   `And(` 在父包里出现 **0 次**，冻结的 `build/research/2dtile/shim2dt.h` 里也没有 `And` ⇒
   本地**无法证签名**（AGENTS 铁律：API 签名必须逐字抄本仓真机跑过的那一版）。
   改成与 `RadiusCellGroup` 判候选**逐条同构**的 `Maxs → Mins → Sub → Mul → Add → 一次 CompareScalar`
   （`L1702–1713` 那一族），代价是每维多 2 条 op（已计入过滤成本 `FILTER_OPS = 14/20`）。
2. **非等分 `(3,2,1)` 切成 `2^DD` 等分。**
   模拟表（`ANALYSIS.md` §2.4）：非等分在 c4 只多赚 1.4 pp、在 c5 **倒亏 10 pp**（过滤成本 17.9% vs 15.5%），
   且 `SCAP` 会因最大子格不变而失去收缩空间。等分还让 `CAPP = 512/S`、`SCAP = {1024, 512}` 有闭式关系。

---

## 7. 复现

```powershell
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
python -X utf8 -B build/v1938_l2sub/sim_shrink.py       # 实价律算账 → _sim.log
python -X utf8 -B build/v1938_l2sub/test_v1938.py       # 插桩 + bn=40 执行计数
python -X utf8 -B build/_suite_vec.py   v1938-cells-l2sub
python -X utf8 -B build/_suite_cells.py v1938-cells-l2sub
python -X utf8 -B build/_suite_seg.py   v1938-cells-l2sub
python -X utf8 -B build/v1032_pc.py     v1938-cells-l2sub 40
python -X utf8 -B build/_prefire_check.py ops/radius/v1938-cells-l2sub --parent=ops/radius/v1923-dma-tiling
```

完整定量分析（含 UB 死区审计、三条不变式证明、风险表）：**`build/v1938_l2sub/ANALYSIS.md`**。
