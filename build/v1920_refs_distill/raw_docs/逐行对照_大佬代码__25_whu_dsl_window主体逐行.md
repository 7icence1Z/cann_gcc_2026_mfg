# 25 · whu pinv_dsl_window.h 206–2981：四个调度变体与精度级联

> 读的范围：`pinv_dsl_window.h` 206–2981 **逐行**（另读 1–205 作上下文）。
> 与 12 号文档的分工：`pv_*` 原语层、cube 原语 + `gemm_v0`（6–70）、
> `PvDslPipelineProducer` 的面板消元内核（502–560）已由 12 号覆盖，本文**不重复**，只在引用处带行号。
> 本文新增量：四个调度变体的**调度差异**（本文灵魂）、顶层角色分派、精度级联、Block* 快路、`PvStageWindow` 总编排。
> 文件路径：`whu_hyosungsink/code/pinv/op_kernel/pinv_dsl_window.h`（全文 2981 行）。以下行号均指此文件。

---

## 〇、先看全景：这份文件里住着什么

| 行号 | 函数 | 角色 |
|---|---|---|
| 72–82 | `rq_*`/`rd_*` | 量化/解码用的小原语（half/int8 搬运） |
| 84–334 | `PvDslWindowRows` | **worker**：两角色流水线的行分片执行者 |
| 338–617 | `PvDslPipelineProducer` | **producer**：两角色流水线的分解者 |
| 621–870 | `PvDslPipelinePreparedRows` | **worker**：三角色流水线版 |
| 874–1162 | `PvDslPipelinePreparedProducer` | **producer**：三角色流水线版（多导出 center 面板） |
| 1166–1266 | `PvDslPipelineTransformer` | **transformer**：三角色流水线第三角色，packet 精修工 |
| 1269–1274 | `pv_pipeline_*` 宏 | 把五个变体绑到 `pvPipelineBuffers` 地址上 |
| 1276–1340 | `FusedRaw` | 两角色顶层调度 + 门槛判定 |
| 1344–1412 | `FusedPreparedRaw` | 三角色顶层调度 + 同一套门槛 |
| 1416–1621 | `FusedQuant` | float→int8 数位量化（级联第一级） |
| 1625–1759 | `FusedDecode` | 数位→float 解码，Kahan 补偿 |
| 1763–1835 | `FusedInteger` | int8 数位平面 GEMM（AIC） |
| 1839–1881 | `FusedHalf` | half GEMM（AIC） |
| 1885–1918 | `FusedNorms` | 列平方和归约 |
| 1922–2128 | `FusedCertify` | 误差预算认证（级联裁决） |
| 2131–2161 | `pc_*`/`FrRestorePipe`/`fr_*` 宏 | 缓存维护、管道指针恢复、地址偏移宏 |
| 2165–2387 | `BlockGemmLegacy`/`BlockGemm` | cube 批量 GEMM（B 缓存 + L0 双缓冲） |
| 2404–2743 | `BlockPack/Product/Decode/Finish/Accumulate` | cube 快路的打包/乘积/解码/收尾 |
| 2747–2981 | `PvStageWindow` | **总编排**：快慢路选择 + 级联驱动 + 邮箱协议 |

整体算法形态：**一次调用里跑一条"精度级联"**——
快路（多核窗口消元求逆）→ 门槛判定 → 边缘情形走 int8 数位 + half 的精化级联 → 认证 → 仍失败走 `PvDslRectangular` 兜底（:2951）。

---

## 一、实现方式（四个调度变体逐个讲）

### 1.1 总对比表（本文的灵魂）

| | WindowRows | PipelineProducer | PreparedRows | PreparedProducer | Transformer |
|---|---|---|---|---|---|
| 行号 | 84–334 | 338–617 | 621–870 | 874–1162 | 1166–1266 |
| 角色 | worker | producer | worker | producer | packet 精修 |
| 配对调度器 | FusedRaw（:1276） | FusedRaw | FusedPreparedRaw（:1344） | FusedPreparedRaw | FusedPreparedRaw |
| 数据所有权 | 本核 strided 行切片 | 整个 n×k 矩阵 | 行切片 + 16 宽 small 副本 | 整个矩阵 | rows×(k+16) packet 包 |
| 读 64B 记录 | :169 | 自己生产 | :708 | 自己生产 | :1211 |
| 写记录/状态 | :325–330（3 float） | :596–603（64B×面板） | :861–866 | :1139–1144 | :1257–1262 |
| 写输出 X | :315–322 | 不写 | :851–858 | 不写 | 不写 |
| cross 旗号 | 0,1,2,3,4 | 0,1,2,3,4 | 0,1,2,3,4,**5** | 0,1,2,3,4,**5** | 0,1,2,3,4,**5** |
| 行更新方式 | 包内消元+包→行 mad(:262) | 本地 brcb+mad(:547–553) | center 本地 mad(:775)+尾列 mad(:797) | 本地 mad + center 导出(:1079) | 包内消元(:1234) |

### 1.2 PvDslWindowRows（84–334）：worker 是怎么活着的

**行所有权：strided 切片，不是连续块**。
:114 `owned = (((n + cores) - 1) - core) / cores`——本核拥有的行数；
:136 `pv_load_rows(pool[0], A[job·n·n + core·n], …, owned, n, (cores-1)·n, stride-k)`——
源侧行距 `(cores-1)*n` 意味着**本核拿的是全局行 `core, core+cores, core+2·cores, …`**。
负载天然均匀（行数差 ≤1），且每核的行散布在整张矩阵上——后面会看到这让"每核收尾"天然并行。

**UB 布局链（:117–129，生成代码的"slot 偏移"全在这里）**：
```
packets = owned*stride          // 本核行切片（行距 stride）
output  = packets + 16*packet_stride   // packet 暂存（每面板最多 16 行）
factors = output + max(owned*k, 512)   // brcb 系数矩阵（与 output 复用！）
meta    = factors + 8*max(factor_rows,16)  // 64B 面板记录落点
norms   = meta + 64            // 行→主元位置 负索引表
vector/product/accumulator/scratch/red = norms+wide 起各 wide
row_indices = red+32           // gather 字节偏移表：i*stride*4（:145）
packet_indices = row_indices+factor_rows  // i*packet_stride*4（:152–154）
mapping = packet_indices+16     // 收尾逆置换字节偏移（:289–292）
```
注意 :119 `factors = output + max((owned*k), 512)`——**factors 与 output 复用同一块**：
application 阶段 output 还没启用，brcb 系数先落这里。这种"按阶段复用"是生成器的常规操作，
但在 PreparedRows 里同名 `factors` 指向了**另一处**（见 1.4），同名不同址是读这份代码最大的坑。

**主循环（:163–283），每面板 16 个主元**：
1. :169 从 GM 读 64B 面板记录 `meta`（谁写的？producer，见 1.3）；
   :174–177 `meta+34 ≤ 0.5 → valid=0`，`meta+32 = power`。**记录布局是跨核契约**：
   `[0..15]`=每主元的全局行号，`[16..31]`=每主元的 1/divisor，`32`=power，`33`=total，`34`=valid。
2. :186–194 面板 0 时把本核整块行切片按 `1/power` 缩放（16320=255×64 分块，单条向量 op 上限）。
3. :197–208 每个主元：若主元行归本核（`selected % cores == core`，:200），
   在本行 `k + first + column` 处写 1（**16 宽"条带"上的单位标记**），随即把本行
   `[first, first+k+16)` 整段存成一行 packet 到 `W[work + packet_begin + column·packet_stride]`（:204）。
   `packet_stride = k+16`（:116）——**packet = k 宽数据窗 + 16 宽条带，条带让 packet 自描述**。
4. :210–211 `cross_set0/wait0(1)`——宣告本面板 packet 已备好。
5. :213 一次读回全部 `rows×packet_stride` packet；:216–227 包内消元：
   gather 出各 packet 的主元列（:217，基址 `column*4`），乘 reciprocal（:219），取负 brcb（:221–222），
   `pv_mad_strided` 让后面的 packet 行消去前面的（:225，行距 `packet_stride/8` 个 32B block）。
6. :229–264 把 packet 应用到本核自己的行：
   :231–233 packet 行复制回本核行（主元行归本核时）；
   :234 gather 本核所有行的主元列；:236–240 主元元素清零；:242 取负；:243 brcb 成系数；
   :245–259 **consumed/live_begin/live_limit 三行决定"哪些列还活着"**：
   `consumed = (pivot_column % 8 == 7) || (pivot_column+1 == n)`（:245），
   `live_begin = (pivot_column/8)*8 + (consumed?8:0)`（:252），
   `live_limit = live_begin + k + (consumed?0:8)`（:259）——
   更新区锚定在主元列的 8 列块边界，**已消费的 8 列半块直接跳过**（这是 12 号文档
   `(pivot/8)*8` 起点的加强版：不但按 8 对齐，还把用完的半块砍掉）；
   :260–263 `pv_mad_strided` 落更新，注意源下标 `… + col_1 - first`（:262）——
   **packet 坐标（从 0 计）到行坐标（从 first 计）的平移就在这一个 `- first` 里**。
7. :266–282 **窗口冲刷握手**：当 `first+rows == window_end < n`（本窗口列耗尽），
   `all_barrier` + 旗号 3（等所有核到齐）→ :274 把本核各行 `[window_end, next)` 列存回
   `W[work + core·k + window_end]`（行距 `cores*k`，跨核散布写）→ 旗号 2、4 握手 → `window_end += window`（:281）。
   窗口模式下 producer 每滑一窗就按 permutation 重装一窗（:477–495），worker 冲刷完旧窗继续。

**收尾（:284–330）**：
:289–292 由 norms 构造 `mapping[j] = pos_j*4`（norms 存 `-(pos+1)`，:199）；
:297–305 对本核每行 gather-平方-累加，`pv_reduce_sum` 得 `inverse`（:308）；
:309–314 `peak = max|row|/power`；
:315–322 每行乘 `1/power` 还原，按 `norms[core + i*cores]` 解码目标行号写入 `X`（:318–321）；
:325–330 打包 `valid/inverse/peak` 三个 float，存 `W[metadata + 2048 + core*8]`——
**每核 8 float 槽、只占 3 个**，顶层调度器一次整段读回（:1307）。

### 1.3 PvDslPipelineProducer（338–617）：分解者（调度面，消元内核见 12 号）

- UB 布局（:371–382）：`scratch=capacity`（capacity=n·k 或 n·window，:373–376），
  `vector = k*8 + scratch + 4096`，`permutation = temporary + k + 64`，`records = permutation + k`。
  与 worker 完全不同的布局链——**同一份生成的头文件里，五套互不相干的 slot 图**。
- 装载：window==0 时一次装全矩阵（:387，n×n）；window>0 时先装 `n×window`（:454，列 gap `n-window`）。
- 预检与归一化：
  :395–412 按 4096 分块扫 `max|x|`（abs→reduce_max，V_S 往返取标量）；
  :414 `magnitude < 1e-1f || ≥ 1.701412e+38f（≈FLT_MAX）→ valid=0`；
  :418–425 **两个 while 把 power 归一成 ≥magnitude 的最小 2 的幂**（先 `×2` 到 ≥，再 `÷2` 收缩到 `<2×`）；
  :428–431（window==0）或 :457–459（window>0）整块乘 `1/power`；
  :433–452 再扫一遍 4096 分块算 `total = Σx²`。
- 面板循环（:476–604）：
  :477–495 **窗口滑动装载**——`panel*16 == window_end` 时：旗号 3/2 握手收 worker 冲刷的列，
  然后 :485–488 **按 permutation 逐行重装**：`original = permutation[row_1]`，
  从 `W[(panel*16) + job·n·stride + original·k]` 装本窗口新列。行交换在装载时兑现，
  本地数据从不搬行（12 号已记此点，这里是它在窗口流下的真实形态）。
  :497–500 `pv_iota + pv_scale_indices` 构造 gather 字节偏移表（`pitch*4`）——主元列提取不写循环。
  :502–560 消元内核（12 号文档已逐行）：两级 `pv_whole_max`（:509–513）、
  `pv_even_max` 合并（:521）、`pv_reduce_scalars` + **bitcast 解码索引**（:524–526）、
  主元下限 `1e-6`（:527）、置换表交换（:532–536）、记录写入（:537–538）、
  brcb + 255 行/64 列双限 mad（:547–553）、主元行交换复制（:555–558）。
  :561–590 面板收缩：`columns`/`next_pitch`（:562–569，窗口态取 `min(remaining, window_end-panel*16-block)`），
  :573–577 `pv_copy_ub_rows` **二维块搬移**把未消行压到新 pitch（16 行一组），
  :581–585 permutation 数组同步前移，:589–590 `size/pitch` 更新。
  :596–603 记录三件套（power/total/valid）写入面板记录 + `cross_set0(0)/(1)` 发布。
- 尾部：:605–614 等 worker 消费完，写 3-float 状态（:608–613，与 worker 同槽位布局）。

### 1.4 PvDslPipelinePreparedRows（621–870）：三角色版的 worker，与 1.2 的五点差异

差异一：**行偏移表改紧凑**。:684 `row_indices[i] = i*16*4`（WindowRows 是 `i*stride*4`，:145）——
因为本核另维护一份 **16 宽紧凑副本 `small`**（:656–657 新增 slot；
:754 `pv_copy_ub_rows(pool[small], pool[first], …, owned, 16, stride-16, 0)` 把本核行切片的
当前面板 16 列压成 16 距小阵）。

差异二：**center 面板本地更新**。:751 从 `W[work + n*packet_stride + panel*256]` 一次装
16×16 center 面板（256 float）——这是 producer 额外导出的（见 1.5）。
:757–777 逐主元：center 列复制进 `small` 的选中行槽（:759–760）；
:761–763 `pp_clear_history` 清该槽 multiplier 的历史列（防上一面板残留）；
:765–771 gather 主元列、主元清零；:773–775 取负 brcb 后
`pv_mad_strided(pool[small], pool[center+column*16], …, 16, owned, …, 2, …)`（:775）——
**16×16 的小消元在 worker 本地做掉，stride 2 = 16/8 个 32B block**。

差异三：**多一支旗号 5**。:779–782 `cross_wait(1)` + `all_barrier` + `set0/wait0(5)`——
等 producer 的 center 导出与 transformer 的 packet 精修全部就绪。

差异四：**packet 应用被拆成两段**。:783–792 packet 行复制回本核行（同 1.2 第 6 步前半）；
:794–800 **尾列更新**：`chunk_1` 从 `first+16` 起（:796），packet 源从 `+16` 起（:797）——
packet 的前 16 列（面板自身）已由 center 本地更新覆盖，worker 只需从第 16 列往后驱动 mad。

差异五：**factors 槽位不同**。:658
`factors = output + max(max(owned*k, 512), (16*factor_rows*8 + owned*16 + 256))`——
output 区现在要放 `16*factor_rows*8` 的 multiplier 矩阵（:755 清零、:774 brcb 落点），
factors 被推到更后面。**与 WindowRows 的 :119 同名不同址**。

### 1.5 PvDslPipelinePreparedProducer（874–1162）：三角色版 producer，与 1.3 的三点差异

差异一：**center 导出是新的**。:1075–1079 消元步里，
`scratch`（主元行取负归一）被再乘 -1 后写入双缓冲暂存槽：
`pool[((panel%2)*256 + ((n+15)/16)*64 + pivot*16) + records]`（:1079）——
`panel%2` **双缓冲**（本面板导出时上一面板的还在被 worker 读），每面板 16×16=256 float。
:1134–1138 整段 256 float 存 `W[(panel*256) + job·n·stride + n*(k+16)]`——
正是 PreparedRows :751 读的位置。

差异二：**守卫外移**。WindowRows/Producer 版里 `copy+scale` 在 `if (1<remaining)` 内
（:539–543）；这里 :1075–1079 无条件执行，`if (1<remaining)`（:1080）只包住
清零/brcb/mad——因为**最后一个主元（remaining==1）也要导出 center**，面板必须完整。

差异三：**多一支旗号 5**。:1132 等 worker/transformer 消费上一面板，
:1147/:1151 发布本面板 center。

### 1.6 PvDslPipelineTransformer（1166–1266）：第三角色，专职 packet 精修

- :1188 `k = k + 16`——**本函数的 k 直接重定义为 packet_stride**，之后所有偏移都按它算
  （:1189–1192：factors=16k、meta=factors+128、product、packet_indices=i·k·4）。
- 每面板事务（:1204–1254）：
  读记录（:1211）→ 读 packets `rows*k`（:1222）→ 逐主元 gather+reciprocal 缩放（:1226–1228）
  → 包内消元（:1229–1236，与 WindowRows :220–227 同构）→ 存回（:1240）→ 旗号 5（:1243–1244）。
- 它做的正是 WindowRows 里 worker 自己顺手做的那段包内消元——**在三角色版里被剥离成专职核**，
  worker 于是只剩"复制 + 尾列 mad"两件轻活。

### 1.7 顶层角色分派：FusedRaw / FusedPreparedRaw（1276–1412）

- 都是 `noinline` 包装（:1276/:1344），UB 只开 4096B（:1288/:1356）——真正的 196352B TPipe
  由被调用的变体自建自毁（:94/:348/:631/:884/:1176）。
- **两角色版**（:1299–1303）：`groups = (blocks*2)/batch`（每作业的核组大小）；
  `vid == groups-1 → producer`，**其余全部 worker**，`cores = groups-1` 传下去。
- **三角色版**（:1367–1375）：`vid+2 < groups || vid < 1 → worker`；
  `vid == max(groups-2,1) → transformer`；`vid == groups-1 → producer`；`cores = max(groups-2,1)`。
  即**末两核专职，前面全 worker**。
- 收尾聚合（两版同构，:1306–1332/:1378–1404）：一次读回全核 3-float 状态（:1307，
  长度 `groups*8` 正对上 worker 的 `core*8` 槽距）；valid 位全与；
  `inverse_total` 求和；:1320–1328 `cutoff = max(√total·rtol, atol/power)`；
  :1329 门槛：`inverse_total ≤ 0 || 81 ≤ (inverse_total·cutoff)² || 3.6e9 ≤ total·inverse_total → invalid`。
  **81 = 9²、3.6e9 = (6e4)²**——条件数代理的两道硬阈。
- :1333–1336 `bid==0` 写 `S[0]` 和 `S[31]` 各一份 valid。

### 1.8 精度级联（1416–2128）：快路不够准时的第二三档

**FusedQuant（:1416–1621）——base-256 四数位编码**：
- :1449/:1536 装入本核行块（strided，同 worker 的行分配风格）；
- :1453–1477 数位分裂链：`×(256/scale)` → `×65536` → rint 取整为 `high` → 余量再 `×65536` 取整为 `low`
  （Dekker 式两级拆分）→ 余量 `×256` 算残差；
- :1480–1485 残差平方和存 `QN[core*16]`（8 float）——**量化误差范数随数据一起交付**；
- :1488–1518 逐数位（part 0–1 × digit 0–1）：`floor((low+128)/256)`（:1491–1498，**128 偏置**把余数
  居中到 [-128,128)）→ 取余 → half→int8（:1508–1510）→ 存 `QA[(4-digit-part*2)…]`（:1513，**数位序倒排**，高位在前）；
  :1516 数位接力 `low = carry`；:1519–1522 part 1 从 `high+low` 起步。
- 生成代码的重复现身：A 与 Y 的量化代码逐行复制两遍（:1449–1530 vs :1536–1616）。

**FusedInteger（:1763–1835）+ FusedHalf（:1839–1881）——数位平面的 cube 级联**：
- `fr_integer` 宏传 `planes=5`（:2155），:1803–1806 `diagonals = min(2*planes-1, 6) = 6`——
  5 个 int8 数位平面组合出 6 条对角带（语义为推断：对角带=数位平面间的乘积层）；
  :1824 `gemm_v0<int8_t,int,32,128,128>` 纯整数 MMA。
- FusedHalf 单平面（:2157 传 planes=1），:1872 `gemm_v0<half,float,32,128,128>`。

**FusedDecode（:1625–1759）——Kahan 补偿的数位回读**：
- :1671–1672 `weight = (scale_a/256)·(scale_y/256)`，每条对角 `×1/256`（:1727）；
- :1673 六条对角循环；:1681–1688 **对角 4 特判**：先把 raw 拆成整数部分与 remainder，多补偿一轮；
- :1693–1704 **twoSum 补偿**：`bv = total-high; av = total-bv; error = (high-av)+(part-bv)`，
  error 累进 `low`（:1704）——向量化的 Kahan 求和，:1707–1726 对 remainder 再来一遍。

**FusedCertify（:1922–2128）——误差预算裁决**：
- :1976–1985 列平方和开方得 `colnorm`、全阵 `rf = ‖A‖·1.001`（:1993）；
- :1997–1999 累加 QN 得 `qa2/qy2`（量化误差范数平方）；
- :2008–2051 **一长串 ×(1/256) 链**把各数位平面的误差贡献折算到位
  （`3.906250e-03 = 1/256`，`1.5625e-2 = 1/64`，`1.525879e-5 = 1/65536`，`3.921569e-3 = 1/255`）；
- :2022–2037 `rr`/`tail` 行级残差上界；:2038 总预算 `da` ×1.25 安全系数；
- :2059–2112 **逐行硬校验**：`bound = scale·colnorm + constant + unit·(|yy|+|cc|)`（:2076–2090）
  减去 `8e-5` 级的预算余量（:2091–2099），`max(bound) > 0 → invalid`（:2101–2109）；
- :2113–2120 状态五元组（valid/corrected/worst/da/rf）存 `S[core*8]`。

### 1.9 Block* 快路与 PvStageWindow 总编排（2389–2981）

- **BlockGemmLegacy（:2189–2312）**：三档 shape 特化（128×128×128 / 128×128×64 / 64×128×64，
  :2229/:2283 按行数路由）；:2235–2241 **B 面板缓存**——`(job,column)` 没变就跳过 B 重装
  （`previous_job_k128/previous_column_k128` 与 -1 哨兵）。
- **BlockGemm（:2314–2384）**：:2349–2367 在此之上加 **L0A/L0B 双缓冲**——
  预发两个 `M_MTE1` 旗号（:2353–2354），循环里 `WaitFlag((kk%2))`、装载双槽、
  `MTE1_M` + `PIPE_M` 屏障 + MMA + 归还旗号；:2379–2381 shape 不合则回落 `bg_legacy`。
- **BlockPack（:2404–2545）**：:2443–2469 分块累加 inverse/total/residual；
  :2471–2475 阶段状态检查（`S[...] ≥ 1e29 → invalid`）；
  :2501–2506 **NaN/Inf 位技巧**：`(*(int32_t*)&f) & 2139095040 == 2139095040`
  （2139095040 = 0x7F800000，指数全 1）——比数值比较链可靠；
  :2518–2524 与 FusedRaw 同款 81/1e15 门槛。
- **BlockDecode（:2608–2656）**：按 4096 块构单位阵（:2631–2636），
  :2639–2642 存 `R1 = I - P`，:2645–2649 再存 `R2 = 2I - P`（`value += identity`）——
  两份输出用途未注明（生成代码的可读性代价实例）。
- **PvStageWindow（:2747–2981）总编排**：
  - :2773 **快路资格门**：`n==256 且 %128==0、batch≤16、(blocks*2)%batch==0、batch*n≤2561、
    workspace 公式不超……`——一整行不可读的复合条件（生成器按具体 shape 算出来的）。
  - AIC 侧（:2776–2813）：`bf_block` → 三连 `br_gemm`（:2783/:2787/:2790）→
    **邮箱服务循环**（:2795–2812）：`pc_invalidate(S[batch*512])`（:2798，见下）→ 读 `next_job`：
    `<0` 停机（`-2` 表示 all_admitted，:2801），否则做 `fr_integer`+`fr_half`。
    **注意 `next_job` 读出来并不参与 GEMM 参数**（:2804/:2808 的偏移不含 job）——邮箱只是闸门。
  - AIV 侧（:2814–2977）：快路走 `bf_decode/bf_pack/bf_finish`；
    慢路 :2834 **prepared 资格门**（UB 预算 48712/44416 float + `window < 4·人均行数+4`），
    不满足走 `fr_raw`。
  - 级联驱动（:2840–2966）：聚合门槛 → `refine`（`1e15 ≤ inverse*total`，:2881）→
    :2893–2900 peak 归一成 2 的幂（×4 余量）→ `fr_quant`（:2901）→
    :2915 邮箱投递 job → `fr_decode/fr_norms`（:2922–2923）→ `fr_certify`（:2931）→
    :2943–2945 二次裁决 → :2948–2959 仍败且 `fallback_enabled` 则 `fr_fallback`（PvDslRectangular）
    → :2960–2965 状态落 `S[job*512+16]`。
  - :2968–2973 `bid==0` 写停机码 `-1-all_admitted`（:2969），与 AIC 的 `<0` 判定闭环。
  - :2979–2980 `PipeBarrier<PIPE_ALL>()` 后返回 `all_admitted`。

### 1.10 支撑机制三件（2131–2161）

- :2133 `pc_invalidate` = `DataCacheCleanAndInvalid<float, SINGLE_CACHE_LINE, CACHELINE_OUT>`——
  **读别人核写的 GM 标量前必须做**；用在邮箱三处（:2798/:2843/:2952）。
- :2134 `pc_done` = `CrossCoreSetFlag<2,PIPE_FIX>(10)`——AIC→AIV 完工旗。
- :2136–2148 `FrRestorePipe`：子 kernel 自建 TPipe 会覆盖全局管道指针
  （BlockPack :2405 用 `*::GetTPipePtr()`），所以每个 `fr_*` 宏（:2152–2161）末尾都挂一句
  `FrRestorePipe(&pipe)` 把指针救回来——**生成器自己处理的调用链卫生**。

---

## 二、好在哪里

1. **角色-数据所有权解耦**（:114/:136 vs :387）。分解者独占全矩阵、执行者按
   `core + r*cores` 领行——消元的"算"与"被算"分离，worker 间零通信，
   负载差 ≤1 行。我方多核 pinv 是"每核领连续行块再互相广播因子"，通信量大得多。
2. **记录即消息**（:596–603 → :169–177）。跨核要传的"本面板 16 个主元行号 + 16 个倒数 +
   power/total/valid"打包成 64B，一次 Store、一次 Load，零次标量往返。
   比我方"逐主元广播 float"少一个数量级的同步次数。
3. **packet 自描述**（:116/:201/:204/:262）。`packet_stride=k+16` 的 16 宽条带 +
   单位标记，让 packet 行在任何 worker 手里都能对号入座；坐标平移浓缩成一个 `- first`（:262）。
4. **窗口列流**（:266–282/:477–495）。列方向只驻留 `window` 列，耗尽即冲刷+按置换重装——
   n=256 时 UB 只需装窗口宽的列，这是"大矩阵塞进 192KB UB"的可行解。
5. **live 半块跳过**（:245–259）。在 12 号 `(pivot/8)*8` 起点之上再砍已消费的 8 列半块，
   面板后半程的列更新量接近减半。
6. **精度级联 + 硬认证**（:2881/:2901/:2931）。不做"祈祷式"精度：门槛量化
   （81=9²、1e15）、int8 数位精化、逐行误差预算（:2076–2109）三道闸，每一步可判定。
7. **标量脏读防御**（:2133/:2798）。GM 邮箱读取前 `DataCacheCleanAndInvalid` 单 cacheline——
   跨核标量通信最隐蔽的坑，他们系统性处理了。
8. **NaN 位判**（:2501–2506）。`& 0x7F800000` 比任何比较链都快且准。
9. **shape 特化不改代码**（:2229–2312 三档 GEMM、:2773/:2834 资格门）。
   分支是生成的，shape 换了重生成即可——"60 份代码"路线在调度层的延续。

---

## 三、不容易想到的

1. **行所有权用 strided 而不是分块**（:136 源行距 `(cores-1)*n`）。分块会造成"主元行总在
   某几核"的偏斜；strided 让每核的候选行均匀撒满整列。代价是 GM 读不连续——他们用
   `pv_load_rows` 的 stride 参数一次吃掉（12 号 2.2 的封装正好派上用场）。
2. **packet 条带**（:116/:201）。给每行 packet 配 16 宽自描述尾巴，等于把
   "这是第几个主元的行"焊进数据本身——下游无需额外元数据传输。
3. **center 面板双缓冲导出**（:1079 `panel%2`、:751）。16×16 的核心小块让 worker
   在本地完成最稠密的更新，producer 只需提前一拍导出；双缓冲让流水不断。
4. **第四个角色只做一件事**（:1166–1266）。Transformer 的存在说明他们的取舍：
   与其让所有 worker 都做包内消元，不如让一个核包办、worker 只剩 copy+mad——
   总工作量没减，但 worker 的关键路径变短了。
5. **twoSum 向量化**（:1693–1704）。Kahan 补偿写成 `bv/av/error/alt` 四条向量 Sub/Add，
   无分支无循环，一行不差地抄了经典标量公式再整体向量化。
6. **对角 4 特判**（:1681–1688）。六条数位对角里第 4 条先拆整数/余数两轮补偿——
   说明他们实测过哪一位的误差最大，而不是均匀对待。
7. **误差预算逐行下放**（:2076–2109）。不是算个总条件数完事，而是把预算拆到
   每行每列与 `colnorm` 相乘、逐行 `max(bound) > 0` 判死——认证本身是数据并行的。
8. **邮箱语义重载**（:2801/:2969）。`-1`/`-2` 两个停机码顺便携带 all_admitted 结果，
   一条消息两种用途，省一次反向通知。
9. **`factors` 与 `output` 分阶段复用**（:119/:658）。生成器知道生命周期不重叠，
   人类手写时会下意识各开一块——UB 就这么省出来的。

---

## 四、容易想错的（含反面：生成代码的可读性代价）

1. **以为 packet 长度是 k**。实际 `packet_stride = k+16`（:116），少 16 列就丢掉整块条带，
   多读 16 列就踩到下一 packet。
2. **以为行更新覆盖整行**。:245–259 的 live 区锚在主元列 8 块边界、只覆盖 ~k 列——
   `live_limit = live_begin + k + (consumed?0:8)`（:259）里那个 `+8` 极易看漏，
   看漏了就少更新一列。
3. **同名不同址**：`factors` 在 WindowRows 是 `output+max(owned*k,512)`（:119），
   在 PreparedRows 被推到 `output+max(max(owned*k,512), 16*factor_rows*8+owned*16+256)`（:658）。
   拿一个变体的布局图去读另一个变体必错。
4. **以为 producer 也写 X**。只有 worker 写输出（:315–322/:851–858），producer 的本地副本
   纯粹是消元工作区——以为它写就会去它身上找结果。
5. **以为邮箱值参与计算**。:2799 读的 `next_job` 并不进入 `fr_integer/fr_half` 参数
   （:2804/:2808），它只是闸门；当成 job 索引去用就错了。
6. **以为 `S[0]` 和 `S[31]` 是两个状态**。:1334–1335 写了两份相同的 valid，用途未注明——
   生成代码"写两份必有隐含消费者"，但代码里找不到解释。
7. **魔法数契约**：records 布局（16+16+3@32/33/34）、`metadata+2048`、`core*8`、
   `packet_begin = first*packet_stride`（:180–184/:719–723 的 condval 门控）分散在
   5 个函数 + 宏（:2151–2161）里，**没有任何一处集中声明**。改一个偏移，编译照过、结果全错。
8. **condval 展开**：每个 if 都生成 `condval_N` 变量（:178–184、:246–259、:515–520、:682–688），
   控制流被拉平成数据流——人读时要自己把 `condval_2/condval_3` 的两个分支在脑内合并
   （:252/:259 的 live 区公式就是这样才显得怪）。
9. **空的 `if ASCEND_IS_AIV {}`**（:96–97/:350–351/:633–634/:886–887/:1178–1179 等）——
   生成器留的空壳，暗示原本有 AIC/AIV 分叉后来坍缩成单路。阅读时是纯噪声。
10. **资格门不可逆推**：:2773（n==256、batch*n≤2561、workspace 十一项和式）与
    :2834（48712/44416 两个 UB 预算）都是生成器按具体 shape 代入算出的结果，
    人只能看到结论看不到推导——**换 shape 必须重生成，手改必崩**。
11. **`R1=I-P` 与 `R2=2I-P` 双份输出**（:2639–2649）用途无注释，第二份是"顺手"还是
    给下游的两个不同消费者，只能反查调用方。
12. **量化代码双份拷贝**（A:1449–1530 / Y:1536–1616）：改 bug 要改两处，漏一处就是
    A/Y 量化不一致这种最难查的错。

---

## 五、与我方对照（我方 v189 pinv，见 09/12 号文档）

| 维度 | whu（本文件） | 我方 v189 |
|---|---|---|
| 多核组织 | producer+worker（或+transformer）角色制，:1299–1303/:1367–1375 | 全核对等，因子靠广播 |
| 行分配 | strided（core+r·cores，:136） | 连续行块 |
| 跨核因子传递 | 64B 记录 + center 面板 + packet（:601/:751/:204） | 逐主元标量/小包广播 |
| 列驻留 | 窗口流 + 冲刷握手（:266–282） | 全列驻留 UB |
| 精度策略 | 归一 2 幂 + 级联 + 逐行认证（:418–425/:2901/:2076） | 单精度直达 + 经验阈值 |
| 求值估计 | inverse=Σx²、peak、位判 NaN（:297–314/:2504） | 无系统估计 |
| 失败处置 | 量化精化 → certify → 兜底 kernel（:2901/:2931/:2951） | 直接判失败 |
| 可读性 | 极低（condval/魔法数/五套 slot 图） | 高 |

**值得吸收的三件**：
1. 角色制 + strided 行所有权——我方下一版多核 pinv 的行分配可以直接换成 `core+r*cores`，
   配合"记录即消息"，广播次数断崖式下降。
2. 跨核 GM 标量必 invalidate（:2133）——我方 v189 的核间状态区没有这层防御，
   属于"还没炸"而不是"不会炸"。
3. 门槛数值化：`81=9²`、`1e15 ≤ inverse·total`、`8e-5` 预算——把"感觉不准了"
   换成可判定的不等式，我方的经验阈值全部可以照此形式化。

**不该抄的**：五套互不相干的 UB slot 图、records 布局的隐式契约、
按 shape 算死的资格门（:2773/:2834）——这些的前提是"有生成器"。
我方手写路线应该抄的是**结构**（角色/所有权/记录/门槛），而不是**布局**。

---

## 附：关键数字常量速查

| 常量 | 含义 | 行号 |
|---|---|---|
| `k = ceil8(n)`、`wide = ceil64(k)` | 列对齐宽 | :112–113/:371–372 |
| `packet_stride = k+16` | packet = k 宽数据窗 + 16 宽条带 | :116/:653 |
| `owned = ceil((n-core)/cores)` | strided 行所有权 | :114/:651 |
| 64 | 面板记录字节数（16 置换+16 倒数+power/total/valid） | :121/:596–598 |
| 2048 / 8192 | 记录区大小 / 每作业 metadata 块 | :330/:131 |
| 16320 = 255×64 | 单条向量 op 元素上限 | :187/:428/:964 |
| 4096 | 装载/扫描分块 | :395/:433 |
| 255 / 2040=255×8 | mad_strided 行块上限 / brcb 系数行距 | :550/:551 |
| 2139095040 = 0x7F800000 | float 指数全 1 掩码（NaN/Inf） | :2504 |
| 81 = 9²、3.6e9 | 条件数代理硬阈 | :1329/:2877 |
| 1e15 / 1e16 | 精化触发阈 | :2881/:2522 |
| 1.701412e+38 | ≈FLT_MAX 上限 | :414/:950 |
| 1e-6 | 主元下限 | :527/:1063 |
| 256/128/65536/1/256 | 数位量化基/偏置/拆分系数 | :1453–1516 |
| 48712 / 44416 | prepared 资格门的 UB 预算（float 数） | :2834 |
| `(blocks*2)/batch` | 每作业核组大小 | :1299/:1367 |
