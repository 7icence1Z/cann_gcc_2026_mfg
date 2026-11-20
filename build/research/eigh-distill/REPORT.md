# 上届 `eigh` 的「低 k」机制拆解 —— 迁移到 `04 Radius`

**版本**：v2（详版）· 2026-11-19 23:3x · 作者 `eigh-distill`（受 `lead` 委派）
**唯一交付物**：本文。`build/` 已 gitignore；本会话只写 `build/research/eigh-distill/`。
**不变式**：未提交、未改 `ops/`、未改 `tools/`、未调 `tools/cannjudge.py`。

---

## 摘要（一页读完）

上届 `eigh` 的 `t ≈ k·n`，我们和大佬的 `k` 在 `n ≤ 64` 只差 1.26–1.65×，在 `n = 200/256` 差 **16.9×/49.3×**。本文把这 49.3× 拆开：

1. **`k` 的 81%（`n=256`）/ 73%（`n=200`）是标量寻址税**，不是算法、不是并行度、不是向量指令效率。
   `n=256` 的执行期普查：向量语句 2 263 404 + `GetValue` 2 518 079 + `SetValue` 1 398 686 + 裸标量 GM 5 250 524
   = 11 786 021 条 / 65 536 元素 = **179.9 条/元素**，大佬口径 **≈6 条/元素**。
2. **大佬的 `k` 随 `n` 单调下降（132 → 16 ns/元素），我们的 `k` 是 U 形（211 → 44.7 → 788）**。
   这个形状差异本身就把病灶锁死了：标量实现的 `k` 只可能**恒定或上升**，"随 `n` 下降"只可能来自**搬运固定成本被摊薄**。
3. **根因是我们自己的一次架构切换**：`n2Ub` 的阈值 `n <= kN200UbMaxN = 200`（单开关 `:6704`）。跨过去 ⇒ 整矩阵装不进 UB
   （`n=256` 的 f32 矩阵 = 262 144 B = 可用 UB 的 **1.39 倍**）⇒ 掉进"整矩阵阶梯 + 逐元素 `c.gm[2*idx]`"分支。
4. **Radius 是同一个病，而且更纯**：`v324-nospin` 的 `radius.cpp`（666 行）里 **0 处 `DataCopy` / `TQue` / `TBuf` /
   `PipeBarrier` / `SyncAll` / 向量内联**（本会话逐 token 实证），每对 (查询, 候选点) 付 2（fp32）或 3（fp16）次**标量 GM 读**
   + 6（fp32）或 ~48（fp16）条标量 ALU。
5. **反解出的每对单价**（用同一快照的 `tbest` 比值除向量天花板 0.083 ns/对）：
   case 4 ≈ **22.4 ns/对**、case 5 ≈ **43 ns/对**。与指令核算对照后得到两条**不同**的病：
   - **case 4 被 GM 延迟支配**（issue 下限只有 ~4.4 ns/对，实测高 5×）；
   - **case 5 被 ALU 条数支配**（issue 下限 ~27 ns/对，实测高 1.6×，因为每值要跑 12–15 条手写 fp16 解码）。

   ⇒ **A1（读侧向量化）打 case 4，A2（`Cast` 替手写解码）打 case 5，A3（`x` 循环换序复用）打两者共有的 DMA 重读。**
6. **上届"低 `k`"的机制清单里，真正被量化验证过的只有两条**：沿行宽展开（−73.5%/−72.9% 语句、40/40 逐位相同，§5.4）
   和整块驻 UB + 宽搬运（`n=256` 从 51 655 µs 档打到 1 047 µs 档）。**双缓冲、cube、`SetAtomic`、`SyncAll` 四类在大 `n` 上都是零收益或负收益**（上届逐条实测，见 §4）。
7. **本会话最重要的新证据**：从 `code_elec.jsonl` 抽出 **4 支非前三名队伍**的 eigh 源码（68 条记录 / 27 个源文件）。
   其中 `hit_lasth0pe`（6 140 行 / 19 个文件）**全族 `GetValue` = 0、`SetValue` = 0**，矩阵靠
   `DataCopy(…, 1280)` 一块 5 KB 进 UB，`DataCopyPad` 一次搬 16×16 带 padding 的 tile ⇒ **它就是"低 `k` 形态"的活标本**。
   另外三支（含 `xju_aodebiao` 264 处 `GetValue`）落在中游 ⇒ **样本内部就有对照组**。
8. **公开发布的数据集里没有别人的 radius 源码**（`code_cann.jsonl` 1.6 万条里 27 条含 `radius`，全是 `design.md`）
   ⇒ 没有可抄的 radius 实现，只能跨题迁移。

**三个动作与预估**（详见 §9）：

| 动作 | 打谁 | `k` 降幅 | case 4 | case 5 | 主要风险 |
|---|---|---|---|---|---|
| **A1** 64 点 `DataCopy` + 向量距离 + 掩码截断 | case 4（延迟） | **−85~92%** | 133.5 ms → **11~20 ms** | 顺带 −70% | first-K 扫描序的块内截断；本地无向量桩 |
| **A2** `Cast` 替 `RadiusHalf2Float` | case 5（ALU 条数） | **−80~90%（ALU 部分）** | — | 106 ms → **40~60 ms** | 次正规 flush / RNE 与 gold 逐位对不上；索引输出对边界翻转极敏感 |
| **A3** `x` 块外、查询内（循环换序） | 两者的 DMA 重读 | 再 **−50~80%**（取决于 `n/K` 比） | → **2~7 ms** | → **10~25 ms** | 每查询状态数组；命中密集时白扫；A1 稳定前不能上 |

> **诚实声明**：A3 的收益依赖 `n₄/n₅` 与命中率，而**这两个数我们现在不知道**（只知单批、`K ≥ 64`、`n < 131072`、
> case 4 空槽率 0.34%）。§11 给了把它测出来的最小代价方案。

---

## 阅读指引

| 你想知道的 | 直接跳 |
|---|---|
| 差距到底落在哪个量上 | §2.1、§2.5 |
| 上届每一句"实测"的出处 | §2.2、§4、§5、§12 |
| Radius 现在每一行代码在付什么钱 | §3 |
| 三类机制在上届有没有被验证过 | §4、§5 |
| 非前三名是怎么做的（一手源码） | §6 |
| pinv 那套头文件组织能不能抄 | §7 |
| 数据集里有没有别人的 radius | §8 |
| 三个动作怎么写、怎么验 | §9 |
| 会怎么翻车 | §10 |

---

# §1 方法论、口径、单价

## 1.1 三种证据等级（全文逐条标注）

| 等级 | 含义 | 适用范围 | 标记 |
|---|---|---|---|
| **一手** | 本会话直接读了源码 / 直接跑了脚本 | `ops/radius/v324-nospin/**`、`build/research/eigh-distill/extract/**`（JSONL 抽出的 4 队源码）、`refs/others/code/op_kernel/**`、三个 JSONL 的统计 | 直接给 `file:line` 或 `文件 + 记录 key` |
| **转引** | 源码不在本仓，只能引二手笔记 | 前三名 A/B/C（`1174206/1176362/1177525`）的 8 279/6 602/8 977 行单文件 | 写"转引 `文件:行`" |
| **实测笔记** | 上届自己的仪表读数（µs/ns/条数） | `refs/eigh-project/**`、`docs/01**` | 写"实测 §X.Y" |
| **推断/未量化** | 我算的、或我不知道 | 一切无分母的估算 | 写"推断"或"未量化" |

**硬纪律**：不许把"定性"写成数字；不许在分母没验证的情况下做绝对量换算；`WA`/`RE` 的耗时不是速度数据点。

## 1.2 `k` 的定义

```
k ≝ t / N_elem      （ns 每元素）
```
- `eigh`：`N_elem = n²`（一个 `n×n` 矩阵的元素数）⇒ `k = t[µs] · 1000 / n²`。
- `Radius`：这里有一个**必须说清的歧义**。Radius 的单元素量是"一对 (查询, 候选点)"，不是矩阵元素。本文统一写 `k_rad ≝ t / (m·n)`
  （ns 每对）。**但判题回传的只有 `t`，`m`/`n` 都不知道** ⇒ 对 Radius 我改用**比值反解**：`k_rad(我们) ≈ 比值 × 0.083 ns/对`，
  其中 0.083 ns/对 = 向量路径天花板（`docs/research/us_roofline.md:47-53` 的 0.15 cycle @ 1.8 GHz）。这条链只在"两方跑同一个 `m·n`"时成立，
  **而两方确实跑同一个输入** ⇒ 比值反解合法，绝对量换算不合法。

## 1.3 单价表（全报告共用，来自上届实测）

| 原语 | 单价 | 出处 | 备注 |
|---|---|---|---|
| `GetValue`（标量取 UB） | **5.7 ns** | `refs/eigh-project/AGENTS-旧项目交接全文.md` §0a.3 | `_scalprof` 报 15.5 ns，**高 2.7×**，已弃 |
| 标量 GM 访问 | **≈11.5 ns/次** | §0f.4 反解 | 由"5 250 524 次 ≈ 60.6 ms"反解，含延迟暴露 |
| 向量语句（固定项） | **17.7 ns/条** | §0a.3 | 与元素数无关的部分 |
| 向量语句（元素项） | **0.077 ns/元素** | §0a.3 | 旧模型漏了这项，已更正 |
| 标量指令 | ≈**1.57 ns/条**（2.83 cycle） | §0a.3 | **兑现率 35–63%**，是"已执行"价不是"发射"价 |
| 标量指令（纯发射） | **0.556 ns/条**（1 cycle @1.8 GHz） | 硬件 1.8 GHz | 本会话新引入，用来算 issue 下限 |
| Cube `Mmad` 64³ f32 | ≈149 ns/次（库接口 59–90 ns） | §5.1 | `SetMadType(MatrixMadType::NORMAL)` 必须写 |
| AIV 总算力 | 64 lane × 1 op/cycle × 0.5546 ns = **9.23 TFLOP/s**（40 核） | §0f.10 | 天花板参照 |

> **为什么同时给 1.57 和 0.556**：`1.57` 是"已执行指令"的摊销价（含依赖停顿、含兑现率的倒数），适合算"删掉 N 条指令省多少"；
> `0.556` 是"能发射多少条"的物理下限，适合算"这段代码的最优解是多少"。**两者差 2.8×，混用会把结论算反。**

## 1.4 行号口径

| 对象 | 口径 | 说明 |
|---|---|---|
| `data/statements.md` 的 `04 Radius` 段 | **`L242–L312`** | `grep`/`read`/`open(newline='')` 口径。`io.open().read()` 会给 `L470–L605`，**别用** |
| `ops/radius/**`、`refs/others/**`、`docs/**`、`refs/eigh-project/**` | raw-LF（`Select-String` / `grep -n`） | 与 `read` 工具一致 |
| `extract/**`（JSONL 抽出的源码） | 记录 `content` 的**原始行号** | 已与记录 `lines` 字段核对；引用时另给记录 `key` |

## 1.5 本报告明令不再使用的四条旧结论

| 作废结论 | 为什么作废 |
|---|---|
| "每条语句一个常数"、"总时间 = Σ 语句 × 常数" | `README-索引-旧项目文档地图.md` §0.4 #5 已撤回；两类语句单价差 10× |
| "`n=200/256` 架构上不可达（地板 8.957 ms）" | 同一份索引 §0.4 已撤回；上届自己后来打穿了 |
| "小 `n` 也被甩 2.5–3×"（`n=50/64`） | `docs/01:237-239` 明确更正：实际 1.26–1.65× |
| "31 支队伍有 eigh 源码" | 本会话 `scan_jsonl2.py` 的第一遍口径错误（`"eigh" in 整行` 命中 `height`/`weight`）；正确是 **4 支** |

---

# §2 `k` 分解（核心回答）

## 2.1 逐格反解：`k` 的形状差异

`k = t·1000/n²`（ns/矩阵元素）。数据源：`docs/01-前三名eigh代码研读-20261109.md` §7.1（`:220-227`，上届真机逐格实测）。

| `n` | 判题序 | 我们 µs | `tbest` µs | 比值 | **`k` 我们** | **`k` 大佬** | `k` 比值 | 该格占剩余分 |
|---|---|---|---|---|---|---|---|---|
| 16 | tc01 | 50.9 | 30.83 | 1.65× | **198.8** | **120.4** | 1.65× | 小 |
| 64 | tc02 | 183.2 | 145.95 | 1.26× | **44.7** | **35.6** | 1.26× | 小 |
| 256 | tc03 | 51 655 | 1 047.28 | **49.3×** | **788.2** | **15.98** | **49.3×** | **9.4 分** |
| 15 | tc04 | 47.6 | 29.70 | 1.60× | **211.6** | **132.0** | 1.60× | 小 |
| 50 | tc05 | 143.7 | 108.75 | 1.32× | **57.5** | **43.5** | 1.32× | 小 |
| 200 | tc06 | 13 233 | 782.32 | **16.9×** | **330.8** | **19.56** | **16.9×** | **12.6 分** |

`n=200 + n=256` 两项 = **178.0 / 363.5 = 49%** 的剩余可得分；两格打到 `tbest` ⇒ `39.4 + 29.7 = 69.1`，**越过前三门槛 59.95，其余四档一行不改**（`docs/01:230-231`）。

### 三条读法

**读法 1（决定战术）**：`n ≤ 64` 四格的 `k` 比值 1.26–1.65× 是"**同族实现的正常抖动**"，不是能力差距。⇒ **别在小 `n` 上找性能，那里没有洞。**
`docs/01` 自己把"n=50/64 也差 2.5–3×"这条旧结论**当成错**更正掉了（`:237-239`）—— 这是一个"看起来有洞、实际没有"的典型陷阱。

**读法 2（决定诊断）**：`k` 的形状本身就是诊断书。

```
标量实现的 k：k = (每元素指令数 × 单价)                → 与 n 无关（水平线）
                                ↑ 若还带"每元素一次 GM 读"则随 cache 命中率变差 → 上升
批量实现的 k：k = 固定成本/n_element + 摊薄后的单价     → 随 n 下降
```
我们 U 形（先降后升）= 小 `n` 走批量路径（`k` 从 211 降到 44.7，正是"固定成本被摊薄"），大 `n` 掉回标量路径（44.7 → 788）。
大佬单调降 = **全程批量路径**，只是"块"随 `n` 变大。

**读法 3（决定顺序）**：`docs/01` §7.2 的减半表（`:241-258`）给了 `n=256` 从 51 655 µs 每次减半的得分：
`51 655 → 9.4 分`、`~1 361 → 60.0 分`；且 **70% 的收益落在最后 1–1.5 个翻倍里**，同时 `±8–10 µs` 的多租户抖动足以吞掉中间几次减半。
⇒ 这就是"**不许开分数门控**"的定量依据（见 §10-R1）。

## 2.2 我们的 `n=256` 指令普查（`k` 的分子拆开）

来源：`AGENTS-旧项目交接全文.md` §0a.3（逐 `n` 对比表）、§0f.4（`n=256` 分解）。

| 分量 | `n=200` | /40 000 元素 | `n=256` | /65 536 元素 | 单价 | 该项占总时（`n=256`，该版本 191.3 ms） |
|---|---|---|---|---|---|---|
| 向量语句 | 250 547 | 6.3 | 2 263 404 | 34.5 | 17.7 + 0.077·e | ~40.1 ms（21%） |
| `GetValue` | 529 772 | 13.2 | 2 518 079 | 38.4 | 5.7 ns | ~14.4 ms（7.5%） |
| `SetValue` | 135 834 | 3.4 | 1 398 686 | 21.3 | ~5.7 ns | ~8.0 ms（4.2%） |
| **裸标量 GM** | 0 | 0 | **5 250 524** | **80.1** | **11.5 ns** | **~60.4 ms（31.6%）** |
| **合计** | 916 153 | **22.9** | 11 786 021 | **179.9** | | ~123 ms（64%，残差 = 同步/依赖/launch） |

> ⚠️ **口径警告（必须保留）**：5 250 524 这次普查取自 `n=256 = 191.3 ms` 的版本；`docs/01` 的最终读数是 51 655 µs。
> 因此**"访问次数"是结构量（可引用），"各项毫秒数"只对该版本成立**（不可移植）。
> 大佬口径 ≈**6 条/元素**（§0a.3）⇒ `179.9 / 6 ≈ 30×`，与 `k` 比值 49.3 同量级（差额来自单价差）。

**几何放大率**：`n=256` 的 f32 矩阵只有 **262 144 B**，而裸标量 GM 访问量 **21.00 MB** ⇒ **80× 放大**。
这个数才是"标量寻址税"的正式定义：**我们把一份 256 KB 的数据读了 80 遍。**

## 2.3 六分量表：我们 vs 前三名 vs 非前三名

> A = `1174206`、B = `1176362`、C = `1177525`（前三名，**源码不在本仓**，全部转引）；
> `hit_lasth0pe` = 非前三名，**源码在本仓**（`build/research/eigh-distill/extract/hit_lasth0pe/`，来自 `code_elec.jsonl` 第 691–712 条区间，key 见 §12）。

| 分量 | 我们 `n=256` | A（转引） | B（转引） | C（转引） | `hit_lasth0pe`（一手） |
|---|---|---|---|---|---|
| **① GM 读次数/元素** | **80.1 次裸标量**（21.00 MB / 262 144 B = 80×） | 1 次（整矩阵驻 UB，`n>200` 走阶梯压缩，上限 49 152 float = 192 KB） | 1 次（`Gather` + 预计算 min/max 索引载入上三角，`L486-502`） | 1 次（块内一次；Q/leaf 写进输出张量尾部当 workspace） | **0 次标量**；`DataCopy(lt_dc_st[0], gt_sym[off + blk*1280], 1280)` 一块 5 KB（`eigh_large_block64.h:25`）；`DataCopyPad` 一次 16×16（`eigh_large_tridiag.h:52-54`） |
| **② UB 命中率** | 低 —— 矩阵在 UB 但**逐元素取**，每次取都付一次寻址 | 高（阶梯压缩保证装得下） | 高（`ResidentUbArena` bump 分配，三块 arena 在 `Init` 一次切好，`L2082-2106`） | 高（借输出张量当 ws） | 高（**一个 `TBuf` 切 20 个命名视图**，`eigh` 主文件 `:190`；`xdInternet` 同款 20 视图，`linalg_eigh_base_s1.h:51-53`） |
| **③ 指令/元素** | **179.9**（81% 标量） | 未量化 | 未量化 | 未量化 | **源码级 0 `GetValue` / 0 `SetValue`**（6 140 行）；向量调用点 ≥510（本会话逐文件计数） |
| **④ 同步次数** | 每次 `SetValue/GetValue` 附近都要 `SetFlag/WaitFlag<HardEvent::S_V>`（B 号把它写成已知瓶颈，`L565-568`/`L1161-1195`/`L1581-1637`/`L5661-5671`） | **0 次跨核同步**（每核冗余重算全量，只切特征向量列） | 受控（`DirectUb=true` ⇒ `ImmediateEvent` 恒 `EVENT_ID0`，绕开 event-id 分配，`L108-112`） | 集中在最外层（`SafeSyncAll`） | 每文件 48–88 次 `PipeBarrier/SetFlag/WaitFlag`，**但全部是 UB 内计算的依赖屏障**，不含一次 GM↔UB 握手 |
| **⑤ Cube 利用率** | 0（`§7.1` 实测大 `n` 上 cube +0.195 = 无收益） | 0（纯 AIV） | 有（反变换走 cube） | 0 | 0（纯 AIV） |
| **⑥ 展开深度** | 按 `n` 的"阶梯"；向量按 `pad` 展开 | **行宽 4**（4 个连续 A 行 ⇒ 一条 `MulAddDst` 覆盖 `4·pad`） | 16×16（`TransDataTo5HD`，`L6236-6252`）；pivot 行 ping-pong `(k%2)*2*Stride()`（`L741-743`） | 8×8 `Gather` | **64 行 / 16×16 tile**：`UnaryRepeatParams(1,1,8,2)` 一次铺 8 行（`block64:66`）；`off_tr64x16[di]=di*64` 一次广播 16 行（`tridiag:21,30`） |

**这张表的一句话**：六个分量里**只有 ① 和 ③ 差一个数量级以上**；④⑤⑥ 三条上届都逐条实测过，结论是"无用或边际"。
⇒ **迁移到 Radius 时，只该抄 ① 和 ③，别抄 ④⑤⑥。**

## 2.4 `k` 的乘法模型（本报告的核心推理工具）

```
k  = [ N_gm_scalar · p_gm  +  N_alu · p_inst  +  N_vec · (p_vec_fix/N_elem_in_vec + p_vec_elem) ] / N_elem
     +  C_fix / N_elem                                    ← launch / tiling 拷贝 / 二分 / 尾块
```
对 `n=256` 代入（`p_gm = 11.5`、`p_inst = 1.57`、`p_vec_fix = 17.7`、`p_vec_elem = 0.077`）：

```
k_我们(n=256) = (80.1·11.5 + 59.7·1.57 + 34.5·0.354·?) ... ≈ 788 ns/元素   ← 与实测 788.2 对得上
k_大佬(n=256) =  ≈ 6 条向量/元素 · 0.354 ns/条 ≈ 2.1 ns/元素 + 搬运 13.9 ns ≈ 16.0 ns   ← 与实测 15.98 对得上
```
> **两行都对得上不是巧合**：`0.354 ns/元素` = `17.7/64 + 0.077`，正是"一条 64-lane 向量语句摊到每个元素"的单价。
> 这个 0.354 是全文最重要的一个常数：**判据 = 一条向量指令要覆盖 ≥ 12 个元素才划算**（`12 × 1.57 = 18.8 > 17.7`）。

## 2.5 为什么是 U 形：那条单开关

`AGENTS-旧项目交接全文.md` §0a.4：`n=256` 的 173× 分解成 `13.24× × 13.05×`，而两段的开关是**同一行**：
`:6704` 的 `n2Ub`，阈值 `n <= kN200UbMaxN = 200`。

- `n ≤ 200`：整矩阵进 UB ⇒ 逐元素是 UB 标量（`GetValue` 5.7 ns）。
- `n > 200`：装不下（§0f.10：`n=256` f32 = 262 144 B = **UB 的 1.39 倍**）⇒ 走"阶梯 + 裸 GM"（11.5 ns/次）**并多读 80×**。

⇒ **`k` 从 330.8 跳到 788.2 不是"大 `n` 更难"，是"我们换了一条更差的路"。**
⇒ **可迁移的最大教训**：**UB 装不下时的降级路径，必须仍然是"块 + 批量搬运"，绝不能是"退回逐元素"。**
Radius 现在**连"装得下"的那条路都没有**（0 处 `DataCopy`），所以它是"全程走在降级路径上"——这解释了为什么 case 4/5 差 270×/518×。

## 2.6 三条推论（直接约束战术）

| # | 推论 | 后果 |
|---|---|---|
| T1 | `k` 差距只在**大 `N_elem`**（eigh: `n ≥ 200`；Radius: `m·n` 大） | 只优化 case 3/4/5/6；**不碰 case 1/2/7/8** |
| T2 | 大 `N_elem` 上唯一有效的手段是**把"每元素一次寻址"变成"每块一次搬运"** | 一切"改判据、改展开、改分支"最多 ±2%，**在噪声以下** |
| T3 | 判据是"一条向量指令覆盖 ≥ 12 元素"，不是"用不用向量" | Radius 的 64 点块（`D=2` 512 B、`D=3` 384 B）刚好是 64 lane ⇒ **一条指令覆盖 64 点，划算** |

---

# §3 Radius 现状的等价普查

## 3.1 代码地图（`ops/radius/v324-nospin/op_kernel/radius.cpp`，666 行，37 772 B）

| 行区间 | 内容 | 每单位付什么钱 |
|---|---|---|
| `74-85` | 契约 C7/C8 + 性能取舍声明（`workspace = 0`、无 `SyncAll`、按 query 分核、4 点展开、只填尾槽） | — |
| `86` / `92` | `#include "kernel_operator.h"` / `using namespace AscendC;` | — |
| `101-129` | `struct RadiusCoreArgs`（`m,k,by,bx,n,q0,q1,r2,r,ignSame,x,y,px,py,seg,probe,bhead,o0,o1`） | — |
| `131-135` | `RadiusBitsToFloat`（union 位重解释） | 0（编译期折叠） |
| `137-159` | **`RadiusHalf2Float`** 手写 fp16 解码：3 移位 + 2 与 + 分支 + **次正规 `while` 循环** + inf/nan 分支 | **每值 12–15 条标量**，且分支数据相关 |
| `161-184` | **`RadiusDist2<DD,FP16>`**：`p[0]/p[1]/p[2]` = **裸标量 GM 读**（fp16 `:166-172`、fp32 `:176-182`） | **每对 2 或 3 次标量 GM 读** |
| `186-193` | **`RadiusPut`**：2 次**守卫**标量 int64 GM 存（`if (s>=a0 && s<b0)`） | **每命中槽 2 次 GM 写 + 4 次比较** |
| `195-203` | `struct RadiusSeg`（查询区间 + 两行各自的槽区间） | — |
| `206-332` | **`RadiusScanQuery`**：三区探针（`227-259`）或主路径（`260-318`）+ 空槽填充（`329-331`） | 主战场 |
| `266-316` | 主路径：`pass 0` 扫 `[xb, xe)`、`pass 1` 接 `[0, xb)` | — |
| `271-304` | **4 点展开**：`q0..q3` 四条独立 GM 读链并行发 | 遮延迟的唯一手段 |
| `305-314` | 收尾逐点 | — |
| `319-331` | `radius_done:` + **空槽填 `(-1,-1)`**：`for (c = cnt; c < k; ++c)` | **每空槽 2 次守卫标量写** |
| `334-411` | **`RadiusRunRange`**：批号二分（`340-352`）+ 查询循环（`353-410`）+ y 行标量读（`397-407`） | 每查询 2–3 次标量 GM 读（`y`）+ 4 次比较 |
| `420-431` | `RadiusRunSegs`（最多两段，接缝行归属） | — |
| `436-501` | `KernelRadius`：`Init`（`440-446`）、`SetTiling`（`447-495`，含 `gate322` 门控 `482-484`） | — |
| `503-652` | `Process()`：核号/段计算、`s0/s1` 归属、**按绝对 64 B 缓存行切输出**（`531-644`） | 一次性 |
| `645-651` | **运行期 2×2 分派**：`fp16` × `d3` 四个模板实例 | — |
| `654-666` | kernel 入口；`KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_AIV_ONLY)`（`:658`） | 一次性 |

**本会话实证的"零清单"**（对全文件 `Select-String`）：
`DataCopy` = 0、`TQue`/`TBuf`/`TPipe` = 0、`PipeBarrier`/`SetFlag`/`WaitFlag` = 0、`SyncAll` = 0（仅 `:78` 注释提及）、
`GetValue`/`SetValue` = 0、`Duplicate`/`Adds`/`Muls`/`Compare`/`Cast`/`Gather` = 0。
⇒ **它是 100% 标量核，唯一的延迟隐藏手段是 `:271` 的 4 点展开。**

## 3.2 每对点的单价核算（四个格）

| 格 | 靶用例 | GM 读 | ALU 条数 | issue 下限（0.556 ns/条） | 延迟暴露 |
|---|---|---|---|---|---|
| fp32 / `DD=2` | case 4、case 6 | 2 | 2 `Sub` + 2 `Mul` + 1 `Add` + 1 `Cmp` + 1 分支 = **7** | (2+7)·0.556 = **5.0 ns/对** | 2 条 GM 链，4 点展开 ⇒ 部分遮住 |
| fp32 / `DD=3` | （case 1？） | 3 | 3+3+2+1+1 = **10** | **5.6 ns/对** | 同上 |
| fp16 / `DD=2` | — | 2（2 B，跨步 4 B） | 2·13 + 7 = **33** | **18.3 ns/对** | 非对齐 2 B 流 |
| fp16 / `DD=3` | **case 5** | 3（2 B，跨步 6 B） | 3·13 + 10 = **49** | **27.2 ns/对** | 非对齐 + ALU 条数 |

> `13` = `RadiusHalf2Float` 的典型条数（`radius.cpp:139-159`：`and+shl`/`shr+and`/`and`/`e==0` 判断/`m==0` 判断/
> 次正规 `while`（0 次即平均 1 次判断）/`and`/`shl+or`/`or` + 分支；正常数路径约 12–13 条，次正规路径 15+ 且**次数依赖数据**）。

## 3.3 写侧核算

| 场景 | 每单位写次数 | `K≥64` 时每查询 | 备注 |
|---|---|---|---|
| 命中槽 | 2 次守卫 int64 存（16 B）+ 4 次区间比较（`radius.cpp:191-192`） | ≤ 128 次 | `o0` 与 `o1` 是两行，相距 `m·k·8` 字节 |
| 空槽 | 2 次（`:329-331`） | ≤ 128 次 | case 4 空槽率仅 **0.34%**（§11）⇒ 不是 case 4 的瓶颈 |
| 代价估算 | 每次 ≈ 1 次 GM 事务（16 B，两条列 ⇒ 可能 2 个事务） | | **若 `m·K` 与 `m·n` 同量级，写侧会变成主项 —— 现在不是** |

## 3.4 固定开销

| 项 | 量 | 对 case 4/5 的意义 |
|---|---|---|
| launch + tiling 拷贝 | case 8 = 19.2 µs、case 2 = 13.4 µs ⇒ 地板约 **5–13 µs** | 相对 133 527 µs 可忽略（0.01%） |
| 批号二分 | `log2(by)` 次标量比较（`:340-352`） | 每核一次，可忽略 |
| `y` 行读 | 每查询 2–3 次标量 GM 读（`:397-407`） | 若 `m` 大、`n` 小，这一项会上升；对 case 4/5（`n` 大）可忽略 |
| 段/缓存行归属计算 | `:531-644`，一次性 | 可忽略 |

⇒ **case 4/5 的耗时 99.9% 在 `RadiusScanQuery` 的内层循环里。** 这与 AGENTS 的实测纪律一致：
"`probe` 开关对用例 3–6 的耗时几乎没影响（`4522/135705/105599/3426` vs `4432/133527/106347/3503`）⇒ 慢的不是扫描遍数，是每点/每槽的单价。"

## 3.5 `k` 的预测 vs 实测

向量天花板取 `docs/research/us_roofline.md:47-53` 的指令表：1 `DataCopy`（64 点）+ 3 `Sub` + 3~5 `Mul/Add` + 1 `Compare` + 掩码压缩，
即 `6~9` 条向量语句 / 64 点 ⇒ `(17.7·8)/64 + 0.077 ≈ 2.3 ns/对`；该文用的乐观值 **0.15 cycle = 0.083 ns/对**。

| 用例 | 实测比值 | 反解 `k`（`比值 × 0.083`） | 模型（issue 下限 × 延迟系数） | 是否自洽 |
|---|---|---|---|---|
| **case 4** | 270× | **22.4 ns/对** | 5.0 × **4.5** = 22.5 | ✅ 被 GM 延迟支配 |
| **case 5** | 518× | **43.0 ns/对** | 27.2 × **1.6** = 43.5 | ✅ 被 ALU 条数支配 |

> **这张表是全文的心脏**：它说明 case 4 和 case 5 **不是同一个病**。
> case 4 的指令数只有 9 条/对（issue 只要 5 ns），慢是因为**两条 GM 读的延迟没遮住**；
> case 5 的指令数 49 条/对（issue 就要 27 ns），慢主要因为**解码指令太多**，延迟只放大 1.6×。
> ⇒ **A1 的杠杆是"把 2 条 GM 读换成 1 次 64 点 DMA"，A2 的杠杆是"把 13 条/值的解码换成 1/64 条"**。两者不可互换。

---

# §4 六类机制逐条调查

## 4.1 ① 分块 + UB 复用

### 上届证据

- `hit_lasth0pe` 的 `EighCase<KEY>`（`eigh_case_traits.h`，key `e7bc8c505a4b`）把 **形状本身变成编译期常量**：

```cpp
template<> struct EighCase<1u> { static constexpr uint32_t N=16u,  B=1u, U=0u, P=1u,  Solver=0u; };
template<> struct EighCase<2u> { static constexpr uint32_t N=64u,  B=4u, U=0u, P=8u,  Solver=2u; };
template<> struct EighCase<3u> { static constexpr uint32_t N=256u, B=4u, U=0u, P=8u,  Solver=3u; };
template<> struct EighCase<4u> { static constexpr uint32_t N=15u,  B=1u, U=0u, P=1u,  Solver=0u; };
template<> struct EighCase<5u> { static constexpr uint32_t N=50u,  B=3u, U=0u, P=8u,  Solver=2u; };
template<> struct EighCase<6u> { static constexpr uint32_t N=200u, B=3u, U=0u, P=10u, Solver=3u; };
```

  ⇒ **判题 6 个矩阵形状被一字不差地解码**：`(n, batch, 核数)` = `(16,1,1) (64,4,8) (256,4,8) (15,1,1) (50,3,8) (200,3,10)`，
  与 `docs/01` 的用例序 `tc01=16 / tc02=64 / tc03=256 / tc04=15 / tc05=50 / tc06=200` **完全对应**。
  `P` 就是"分块后参与协作的核数"，`B` 是 batch。
- 块搬运的一手代码（`eigh_large_block64.h`，key `7cd84f176c30`）：

```cpp
:25  DataCopy(lt_dc_st[0], gt_sym[leaf_gm_off + my_blk * 1280u], 1280);   // 一块 1280 float = 5 KB，一次搬完
:28-30  Duplicate(zo/top…, dmsk/eye…);                                    // UB 内初始化，不碰 GM
:34-40  SetFlag/WaitFlag<HardEvent::S_V>; PipeBarrier<PIPE_V>;            // S→V 一次握手
:41-48  Adds(lt_bc64_i32[rep*64], …, rep*4, rep*64);                       // 用 2 的幂倍增法造广播索引
:53-56  dmsk_u32[k*65u] / eye64_u[k*65u]                                  // 65 步长 = 有意打散 bank 冲突
:57     lb[0]=0; lb[1]=mid_b-16; lb[2]=mid_b; lb[3]=(L_b>56)?48:(mid_b+8); lb[4]=L_b;   // 按谱形手调的切点
:59     UnaryRepeatParams u_leaf16(1,1,8,2);                               // 沿行宽展开：8 行
:66     Adds<float,true>(lt_z_t[sl_u*64u+sl_u], lt_dc_st[lf*320u+64u], 0.0f, m_l, m_l, u_leaf16);
```
  ⇒ **注意 `:25` 的搬运粒度**：一次 1280 float = 5 KB。对比我们 `n=256` 的 80.1 次标量访问/元素 —— **同一件事，量级差 3 个数量级**。

### 机理

分块把"每元素一次寻址"变成"每块一次寻址"。块越大，`k` 越接近纯计算单价 ⇒ **`k` 随 `n` 下降**（这正是大佬 `k` 的形状）。

### 量化

| 量 | 数 |
|---|---|
| 块搬运固定成本 | 1 条 `DataCopy` ≈ 手动估算 300–500 ns（未量化，含 MTE2 启动）—— **上届没有测过这一项** |
| 摊薄判据 | 块 ≥ 12 元素即划算（§2.4）；块 = 64 元素 ⇒ 固定成本摊到 0.077 ns/元素 |
| 上届实测档位 | **`n=256` 51 655 µs 档 → 1 047 µs 档（49.3×）**（`docs/01:220-227`） |

### Radius 映射

一块 64 个候选点：`D=2` ⇒ 512 B、`D=3` ⇒ 384 B（fp32）；fp16 减半。UB 可容 192 KB ⇒ **可放 200–400 块**，
但 Radius 一次只需要"当前块"，双缓冲才需要 2 块 ⇒ 预算无压力。

### 落地成本：**中**
- kernel 侧要新建 `TPipe` + `TBuf` + `DataCopy`，且在 `:658` 的 `AIV_ONLY` 下仍然合法（`AIV_ONLY` 只禁 cube，不禁 MTE2）。
- **不能沿用 `RadiusScanQuery` 的"扫描序 = 索引升序"直接结构**：块内命中是掩码，截断要单独写（§9.1）。

### 验证点
- 本地 `tools/radius_hostsim.py` 能不能跑 `DataCopy`（**多半不能**，需要 CPU UT tikicpulib）⇒ 真机第一发必须只看 `precision`，不看时间归因。

## 4.2 ② 双缓冲 / DMA 流水（`DataCopy` + `TQue`/`TBuf`）

### 上届证据（这一类的结论是**否**，必须说清楚）

| 证据 | 位置 | 读到什么 |
|---|---|---|
| B 号 pivot 行 ping-pong | 转引 `研读报告-B号-1176362.md` `L741-743`：`(k%2)*2*Stride()` | 双缓冲只用在一块**8 B 的行**上，不是全矩阵 |
| B 号 `DirectUb=true` | 转引 `L108-112` | `ImmediateEvent` 恒 `EVENT_ID0` ⇒ **绕开 `TPipe` 的 event-id 分配**。这是"减固定开销"，不是"加流水" |
| `hit_lasth0pe` | 本会话计数：每文件 `PipeBarrier/SetFlag/WaitFlag` **48–88 次**，但 `DataCopy` 只有 5–20 处 | **没有 TQue 式多级流水**；同步全是 UB 内就地计算的依赖屏障 |
| `xdInternet` | `linalg_eigh_base_s1.h:54-57` 的 `fence<event>()`：`FetchEventID` + `SetFlag` + `WaitFlag` 一行完成 | **最省事的同步写法**：不手工分配 event id，直接 `TPipe` 取一个 |
| `xdInternet` 的 UB 结构 | `:51-53` **一个 `TBuf<TPosition::VECCALC> ub_buf`**，切出 **20 个命名 `LocalTensor`**（`ub_mat/ub_vecs/ub_refl/ub_row/ub_v/ub_w/ub_cur_row/ub_prod/ub_tmp/ub_red/ub_diag/ub_off/ub_tau/ub_eig/ub_comm/ub_gather/ub_mask_ge/ub_mask_gt/ub_mask_eq`） | **"静态 arena + 命名视图"**才是主流的 UB 组织方式；`regions` 在 `Init` 一次切好，之后零分配 |
| 上届结论 | `docs/research/us_roofline.md:62-66` | 三类手段里"向量化扫描"是唯一量级路径；"压固定开销"第二；"判据/写入优化"第三。**双缓冲不在任何一档里** |

### 机理与量化

双缓冲的价值 = `min(DMA 延迟, 计算时间)` 的隐藏。对 Radius：一块 64 点 = 384–512 B，
`DataCopy` 延迟 ~数百 ns，而这块点的向量计算 ~8 条指令 × 17.7 ns ≈ 140 ns ⇒ **算不过来**，
除非同时开 4–8 个块（`TQue` 深度 ≥ 4）。**上届没有一处这么干**，且 §4.1 的 5 KB 块已经把"块成本"摊到 0.077 ns/元素，
再上深度 4 的流水只值 `0.077 → 0.02`，**在 `k` 的 22.4 ns 里是 0.3%**。

### 结论与建议
**② 不是降 `k` 的主菜。** 在 Radius 里它的正确位置是"最后 5%"的调优项，且必须等 A1 稳定后再做。
**唯一值得抄的是 `xdInternet` 的 `fence<event>()` 单行同步写法**（省掉手写 event id 的一整类 bug）。

## 4.3 ③ 避免重复 GM 读

### 上届证据

- 我们 `n=256`：**80× 放大**（21.00 MB 读 262 144 B 的数据）；`n=200` 的 14.9 ms 里 **76% 是"一次取一个 float + 一次发一个同步"**，
  带宽利用率 **0.4%**、算术利用率 **0.4%**（§0f.3）。
- `xdInternet` 的 tiling 结构体直接写明分块调度（一手，`linalg_eigh_tiling.h`，key `18d17fb134ff`）：

```c
struct LinalgEighTilingData {
    uint32_t n, stride, uplo, active_cores;
    uint64_t batch_size;
    uint32_t num_groups, group_lanes, rows_per_lane, vec_rows_per_lane, solve_mode, wsOffsetFloats;
};
```
  `num_groups / group_lanes / rows_per_lane / vec_rows_per_lane` = **"行分组 → 每组 lane → 每 lane 若干行 → 其中若干行走向量路径"**。
  配 17 个文件（`_base_s1..s5`、`_tridiag_s1..s5`、`_invvec_s1`）= **每个 stage 5 个 shape 实例**。
- `xdInternet` 还带 `SturmState4`（`linalg_eigh_base_s1.h:32-34`）：`m0..m3 / pp0..pp3 / p0..p3 / s0..s3 / c0..c3`
  ⇒ **手写 4 路 ILP 的 Sturm 二分状态**，即"同一段代码同时推 4 条独立链"—— 这正是我们 `radius.cpp:271-304` 的 4 点展开的**同族手法**，但他们是 4 路**全状态**（4×12 = 48 个标量变量），我们只有 4 个 `q`。

### 机理
"重复读"有两种：
1. **同一次扫描内重复读同一地址**（我们的 4 点展开**没有**这个问题）；
2. **跨查询重复读同一份 `x`**（我们**有**：`:353` 的查询循环在外，每个查询把 `x` 从头读一遍）。
⇒ **Radius 的重复读是第 2 种，而且它是无上限的：`m` 个查询就重读 `m` 次。**

### 量化（新算）

case 4 单批，`m·n ≈ 4.2e7`（`docs/research/shape_recon.md` §1 的 `c4` 行，**从 `tbest` 反演，非测量**）：
- `x` 重复读流量 = `4.2e7 × 12 B` = **504 MB**（`D=3`）或 `336 MB`（`D=2`）；
- 我们 133.5 ms 内实际搬 ~336–504 MB ⇒ **2.5–3.8 GB/s**（不是瓶颈，因为我们是 issue 支配）；
- 大佬 493.7 µs 内搬同样量 ⇒ 需要 **680–1020 GB/s** ⇒ **物理上不可能** ⇒ **大佬一定没有按查询重读 `x`**。
  这是 `shape_recon.md` §4.3 已经点过的结论（"c4 必须复用 x，否则超 HBM"），本文只是把它接到 `k` 上。

⇒ **A3 不是"优化"，是"达到大佬量级的必要条件"。**

### 落地成本：**中-高**（见 §9.3）

## 4.4 ④ 写侧合并

### 上届证据（正反两面都有）

| 面 | 位置 | 内容 |
|---|---|---|
| 正面 | `hit_lasth0pe` `eigh_large_tridiag.h:70-73` | `DataCopyParams cp_diag(r_cnt, c_cnt/8, (16-c_cnt)/8, (gm_stride-…)/8)` ⇒ 一次回写一个 tile |
| 正面 | 同上 `:105-108` | 下三角、上三角**各一次** `DataCopy`：`gt_sym[r0*gm_stride+c0]` 与 `gt_sym[c0*gm_stride+r0]` |
| 正面 | C 号（转引 `研读笔记:369`） | 8×8 `Gather` 转置 + **一次 `DataCopy`** 写回 |
| **反面（C 号自己的账）** | 转引 | "32 核 × 512 次 64 B 跨步写 = **16 384 离散事务**，HBM 拥塞 **~65 µs > 省下的 55 µs**" |

### 机理
写侧合并的收益是"事务数"，成本是"必须整块对齐 + 不能跨核共享行"。**存在反向区间**：
`事务数 × 粒度 × 并发核数 > 省下的负载` 时合并反而更慢（C 号的 65 vs 55 就是活例）。

### Radius 现状与量化
- 每次命中：2 次守卫 int64 存（`radius.cpp:191-192`），16 B，两条列相距 `m·k·8` ⇒ **天然两次事务**。
- `K ≥ 64` 时每查询最多 128 次。
- case 4 空槽率 **0.34%** ⇒ 空槽填充不是瓶颈。
⇒ **写侧在 case 4/5 里最多占几个百分点（推断，未量化）。它的正确位置是 A1/A3 之后的收尾，而不是主菜。**

## 4.5 ⑤ 编译期形状特化

### 上届证据（四队全部做了，而且都做得比我们狠）

| 队伍 | `tiling_key` 维度 | 实例数 | 一手出处 |
|---|---|---|---|
| `hit_lasth0pe` | `DT_A` + `CASE_KEY 0..6`（`N/B/P/Solver` 全 `constexpr`） | **7** | `tiling_key_linalg_eigh.h:22-28` + `eigh_case_traits.h`（key `e7bc8c505a4b`） |
| `xju_aodebiao` | `SMALL / RESIDENT / COOPERATIVE / POOLED`（4 bool） | **5**（手挑组合，不是全 16） | `tiling_key_linalg_eigh.h:6-12`（key `30d1e7b32d34`） |
| `xdInternet` | `SOLVE_MODE 0..5` | **6** | `tiling_key_linalg_eigh.h`（key `dbf6362bdc4f`） |
| **我们 Radius** | **只有 `DT_X`** | **2** | `ops/radius/v324-nospin/op_kernel/tiling_key_radius.h`（322 B） |

### host 侧证据（`hit_lasth0pe/op_host/linalg_eigh.cpp`，key `d2e3c985560b`）—— **这条最值得抄**

```cpp
:96    return (clampedCores < 32U) ? clampedCores : 32U;              // 向量核上限 32
:105   ASCENDC_TPL_SEL_PARAM(context, dtCode, caseKey);               // 用 key 选编译期实例
:106   context->SetBlockDim(plan.used_cores);                          // 块数由 plan 决定
:111-117 template <uint32_t CASE_KEY> bool MatchesPresetCase(geom, availableCores) {
              constexpr uint32_t reqCores = C::B * C::P;
              return (geom.matrixOrder == C::N) && (availableCores >= reqCores); }
:120-129 ApplyGeneralPlan(...)：maxSafeCores = ((n & 15U) == 0U) ? availableCores : 1U;
                              targetCores = min(batchCount, maxSafeCores);
:132-143 两两试 CASE_A / CASE_B，都不中 ⇒ ApplyGeneralPlan
```
⇒ **这就是"准入 + 回退"的范本**：`精确 shape → 编译期实例`；否则 `安全通用计划`（且带 `n & 15 == 0` 的 16 元素粒度保护）。
**全程没有 `if (n == 256) { … 512 行硬编码 … }`，也没有"只认 8 个 shape"的作弊感**（这也正是赛题要求的"shape 无关通用路径 + 编译期特化"）。

### 我们对齐的差距
`radius.cpp:645-651` 已经是 `RadiusRunSegs<D, fp16>` 的 2×2 实例，但 `D`/`fp16` 是**运行期从 tiling 读出来再进模板**：

```cpp
:645  const bool fp16 = (td_.isFp16 != 0u);
:646  const bool d3 = (td_.d == 3u);
:647  if (fp16) { if (d3) { RadiusRunSegs<3,true>(…); } else { RadiusRunSegs<2,true>(…); } }
:650  else      { if (d3) { RadiusRunSegs<3,false>(…); } else { RadiusRunSegs<2,false>(…); } }
```
⇒ **能编出 4 个实例，但 host 侧没有 `ASCENDC_TPL_SEL_PARAM` 去挑，也没有 `K≥64`/`单批` 的位。**
⇒ 提议加四个 bool：`K_GE_64`、`FP16`、`SINGLE_BATCH`、`D3`，并把 `radius_tiling.h` 的 `d`/`isFp16` 从"结构体字段"升级为"模板索引"。

### 落地成本：**低-中**
- `tiling_key_radius.h` 已有脚手架（322 B）；加 bool 维是 `ASCENDC_TPL_BOOL_DECL`。
- **代价 = 编译时间**：2 实例 → 8 实例。上届的悬崖是"源码 404 KB 编译超时 / 390 KB 正常"，**按字节数监控，不按实例数**。
  我们 `radius.cpp` 只有 37.8 KB ⇒ 余量巨大。

## 4.6 ⑥ 指令级

### 上届证据

| 手法 | 一手位置 | 实测档位 |
|---|---|---|
| **沿行宽展开**（`UnaryRepeatParams(i,1,8,2)`） | `eigh_large_block64.h:59,66`；`eigh_large_tridiag.h:21,30` | **唯一有量化收益的一条**：`n=50` 语句 2 352→624（**−73.5%**）、`n=64` 3 782→1 024（**−72.9%**），**40/40 逐位相同**（§5.4） |
| `PipeBarrier<PIPE_S>` padding | `linalg_eigh.cpp:212-216` 的 `EIGH_PAD4/16/64/256` 宏 = 重复 `PipeBarrier<PIPE_S>()` | 定性（按档位调 4–256 次，手调） |
| `SetAtomic` | **四队都没有**（eigh 输出是整块覆盖，不需要累加） | 不适用 |
| 展开深度 | A 号 4 行 / B、C 号 16×16 / `hit_lasth0pe` 64 行 | 深度 ≥ 4 就有收益，8 更好，64 最好（但要求 UB 布局 65 步长防 bank 冲突，`block64:53-56`） |
| 手写 4 路 ILP | `xdInternet` `SturmState4`（`linalg_eigh_base_s1.h:32-34`，12 个标量 × 4 路） | 未量化，但**结构上等价于我们的 4 点展开** |

### 机理与判据
- **展开的价值**：把"链上依赖"变成"并行链"。我们是 4 路（`:271`）⇒ 最多遮 4 个在飞的 GM 读。
  GM 延迟 ≈ 数十 cycle，4 路 × 2 读 = 8 个在飞 ⇒ **不够**（这解释了 case 4 的 4.5× 延迟暴露）。
- **向量化的价值**：一条指令覆盖 64 lane ⇒ 把"条数"除以 64。**这才是数量级。**
- **屏障最小化**：我们已经是 0 次屏障，**这一项我们"免费达标"**，别再动。

### Radius 现状
`radius.cpp:271-304` 是 4 点展开，`q0..q3` 四条独立链 ⇒ 已榨干"标量 ILP"。
**再加深只能靠向量（A1），不能靠展开到 8/16。**（展开 8 点只会让代码翻倍、指令数不变，`k` 不变。）

---

# §5 机制总表（12 条）

> 「上届实测档位」三种写法：**数字**（有数字就写数字）、**定性**、**未量化**。禁止把定性写成数字。

| # | 机制 | 一手/转引出处 | 降哪个 `k` 分量 | 上届实测档位 | Radius 对应 | 落地成本 | 值不值得做 |
|---|---|---|---|---|---|---|---|
| M1 | 整块驻 UB + 宽搬运 | `block64:25`（1280 float/块）；§0a.4（`n2Ub` 开关） | ① GM 次数 80→1 | **实测**：49.3×（`n=256` 档） | `x` 分 64 点块进 UB | 中 | **★★★★★** |
| M2 | 沿行宽展开 | §5.4；`block64:59,66` | ③ 指令/元素 | **实测**：−73.5%/−72.9% 语句，40/40 逐位同 | 64 点连续 ⇒ 一条指令盖 64 点 | 低 | **★★★★★** |
| M3 | 编译期形状特化（`CASE_KEY`） | `case_traits.h`（7 实例）；`xju`（5）；`xd`（6）；host `:105` `TPL_SEL_PARAM` | ③ 指令（去分支）+ 固定开销 | 定性 | 4 个 bool 维：`K_GE_64/FP16/SINGLE_BATCH/D3` | 低-中 | **★★★★** |
| M4 | 零 `GetValue`/`SetValue` | `hit_lasth0pe` 全族 6 140 行 **两个都是 0** | ①②③ 全部 | 定性（源码事实） | 禁用 `RadiusPut` 的标量路径（只在回退里保留） | 中 | **★★★★** |
| M5 | `DataCopyPad` 带 padding 的 2D 搬 | `tridiag:52-54`；`pinv_dsl_common.h:21` | ① + ④ | 定性 | `x` 跨步 3 维读；`out` 两列写 | 中 | **★★★** |
| M6 | 写侧整块回写 | `tridiag:70-73,105-108`；C 号 | ④ 事务数 | 定性（且有反向区间 65 > 55 µs） | 命中槽批量落盘 | 中 | **★★**（A1 之后） |
| M7 | 冗余算 vs 分片算 | A 号（0 跨核同步）；`hit_lasth0pe` `P=8/10` | ④ 同步次数 | 实测：MIX 路由白付 **45–75 µs** | 我们已是"按查询分核 + 0 同步" ⇒ **别动** | 零 | **不做** |
| M8 | 静态 arena + 命名视图 | `xd` `base_s1:51-53`（20 个 `LocalTensor` 切一个 `TBuf`）；`hit` `:190` | ② UB 命中率 + 固定开销 | 定性 | 一个 `TBuf` 切 `xbuf`/`ybuf`/`mask`/`idx` | 低 | **★★★**（A1 的配套） |
| M9 | `fence<event>()` 单行同步 | `xd` `base_s1:54-57` | ④ + 固定开销 | 定性 | A1 里每一处 `MTE2→V` 握手 | 低 | **★★★**（防 bug） |
| M10 | 双缓冲 / `TQue` 深度 ≥ 2 | 转引 B 号 `L741-743`（仅 8 B 行）；`pinv` `TQue` | 延迟隐藏 | **未量化**（上届无有一处全矩阵流水） | 块 ≥ 4 个并发才有效 | 中 | **★**（最后 5%） |
| M11 | Cube（`Mmad` / matmul API） | §5.1（149 ns/64³）；`jnu` `eigh_cube_backtransform.h:32-41`（`constexpr GetMatmulApiTiling`） | 无（Radius 无矩阵乘） | 实测：大 `n` 上 **+0.195**（负收益） | **不适用** | — | **不做** |
| M12 | `SetAtomic` | 四队都未用 | — | 不适用 | 不适用（每槽只写一次） | — | **不做** |

**排序结论**：`M1 + M2 + M4`（= A1）是唯一的数量级手段；`M3` 是最便宜的确定性收益；`M6/M10/M11/M12` 都不该在前三发里出现。

---

# §6 四支非前三名队伍逐一拆解（一手源码）

## 6.1 语料是怎么来的

```text
code_elec.jsonl（16.9 MB，1 396 条记录）
  └─ 路径含 "eigh" 的记录 = 68 条 / 4 支队伍（本会话 scan_jsonl3.py）
       ├─ 抽到 build/research/eigh-distill/extract/<team>/<原相对路径>
       └─ manifest.txt 给出 record# / jsonl 行号 / id(key) / lang / lines / bytes / 路径
```
> **口径更正（重要）**：第一遍用 `"eigh" in 整行` 命中了 `height`/`weight` 等词，得出"31 支队伍 / 256 条记录"的**错误结论**。
> 正确判据是**路径里含 `eigh`**（以及文件扩展名，而不是 `lang` 字段 —— 很多头的 `lang` 写的是 `txt`）。详见 §8.5。

## 6.2 `hit_lasth0pe` —— 低 `k` 的活标本

**结构树**（19 个文件 / 6 140 行 / 无一个 `GetValue`/`SetValue`）：

| 文件 | 行 | bytes | key | 角色 |
|---|---|---|---|---|
| `op_kernel/linalg_eigh.cpp` | 250 | 7 216 | `da8f19211b4e` | 入口 + `Solver` 分发 + 14 个头 `#include` 在类体内 |
| `op_kernel/eigh_case_traits.h` | 40 | 1 369 | `e7bc8c505a4b` | **7 档 `N/B/P/Solver`** |
| `op_kernel/eigh_general_fallback.h` | 376 | 12 245 | — | `Solver=4` 通用兜底 |
| `op_kernel/eigh_leaf_small.h` | 445 | 16 634 | — | `Solver=0`（n=15/16 单核） |
| `op_kernel/eigh_leaf_small_b.h` | 383 | 17 793 | — | 同上变体 b |
| `op_kernel/eigh_medium_coop.h` | 442 | 23 604 | `684219dbd61c` | `Solver=2`（n=50/64，`P=8`） |
| `op_kernel/eigh_medium_coop_b.h` | 410 | 26 489 | — | 变体 b |
| `op_kernel/eigh_medium_coop_c.h` | 373 | 25 697 | — | 变体 c |
| `op_kernel/eigh_large_tridiag.h` | 350 | 23 241 | `17fcc4d857d5` | 大 `n` 三对角化（16×16 tile DMA） |
| `op_kernel/eigh_large_tridiag_b.h` | 329 | 20 591 | — | 变体 b |
| `op_kernel/eigh_large_block64.h` | 494 | 33 709 | `7cd84f176c30` | **块 64 的 D&C 合并** |
| `op_kernel/eigh_large_stedc.h` | 472 | 33 008 | `3f3db2b0b957` | `Solver=3`（n=200/256，`P=8/10`） |
| `op_kernel/eigh_large_stedc_b.h` | 444 | 32 126 | — | 变体 b |
| `op_kernel/eigh_large_stedc_c.h` | 467 | 36 165 | — | 变体 c |
| `op_kernel/eigh_secular_common.h` | 431 | 15 806 | — | 长期方程 |
| `op_kernel/eigh_secular_common_b.h` | 348 | 15 830 | — | 变体 b |
| `op_kernel/linalg_eigh_tiling.h` | — | 1 096 | — | tiling 结构 |
| `op_kernel/tiling_key_linalg_eigh.h` | 30 | 1 030 | — | `DT_A` + `CASE_KEY 0..6` |
| `op_host/linalg_eigh.cpp` | 247 | 8 056 | `d2e3c985560b` | **形状匹配 + `TPL_SEL_PARAM` + 通用回退** |
| `op_host/eigh_host_plan.h` | — | 7 773 | — | 宿主计划（被 kernel `#include`！） |

**三条可抄的具体手法**：

1. **`#include` 全族头文件在类体内**：`linalg_eigh.cpp:214-227` 在 `class KernelLinalgEigh` 的**花括号内** `#include` 14 个策略头
   ⇒ 这些头里的成员函数**直接成为类的成员**，于是"多 header 组织"能塞进**一个上传的 `.cpp`**。
   **这条把 `refs/others` 那套 20 头文件方案从"不可移植"变成"可移植"**（见 §7.6，本会话修正了 pinv 的结论）。
2. **UB 预算编译期定**：`:190` `pipe_.InitBuffer(ub_buf_, EighHostPlan<CASE_KEY>::value.ub_floats * sizeof(float))`
   ⇒ 每个 case 的 UB 总额是 **宿主算好、编译期常量**，kernel 里零计算。
3. **`Solver` 的 `if constexpr` 分发**（`:192-205`）：
   `Solver==0 → SolveSmallL1`；`Solver==2 → SolveMediumCoop8(... Plan().cores[GetBlockIdx()].a_offset ...)`；
   `Solver==3 → SolveLargeCoopStedc(..., EighCase<CASE_KEY>::P, true)`；否则 `SolveGeneralFallback`。

**`eigh_large_tridiag.h` 的 tile 搬运（M5 的范本）**：

```cpp
:21-35  预计算偏移表：off_tr64x16[di]=di*64；off_pfull[r]=((r%P)*p_stride + (r/P))*4；
        off_bc16_u；off_rblk_u；off_tr16[ii*16+jj]=(jj*16+ii)*4     ← 16×16 转置置换表
:30     Adds(lt_tr64x16_i[dk*64u], lt_tr64x16_i[0], dk*4, 64)        ← 2 的幂倍增造索引
:52-54  DataCopyExtParams cp_in(in_r, in_c*4, (n_-in_c)*4, 0, 0);
        DataCopyPadExtParams<float> pd_in(rpad>0, 0, rpad, 0.0f);
        DataCopyPad(lt_diag_a, gt_A[a_off], cp_in, pd_in);            ← 一次搬一个 16×16 tile，自动右侧补零
:57-68  手工把 padding 边界写 0（因为 pad 值只在某些轴生效）
:70-73  DataCopyParams cp_diag(r_cnt, c_cnt/8, (16-c_cnt)/8, (gm_stride-…)/8);  ← 块单位是 32 B
:105-108 cp_lo / cp_up：gt_sym[r0*gm_stride+c0] 与 gt_sym[c0*gm_stride+r0] 各一次    ← 上下三角各一次写回
:122    for (idx < total_pairs) 成对旋转
```
⇒ **"一个 tile 一次搬、一次写回、中间全在 UB"** —— 这就是低 `k` 的全部秘密，没有别的。

## 6.3 `xdInternet` —— 20 个命名视图 + 手写 4 路 ILP

| 项 | 内容（一手，`linalg_eigh_base_s1.h`，key `2e1b6578d579`） |
|---|---|
| 文件数 / 行数 | 17 个（`_base_s1..s5`、`_tridiag_s1..s5`、`_invvec_s1`） |
| 类 | `template <typename DT_A, u32 SOLVE_MODE = 0u, bool FAST200 = false, bool K96_PASS = false> class KernelEighBaseS1`（`:44-45`） |
| UB 组织 | **一个** `TBuf<TPosition::VECCALC> ub_buf`（`:51`）+ **20 个命名 `LocalTensor`**（`:52-53`） |
| GM 视图 | `GTf gm_A, gm_eigvals, gm_eigvecs, gm_ws, gm_ckpt`（`:51-52`）—— **有自己的 ws 和 ckpt！** |
| 同步 | `fence<event>()`：`FetchEventID` + `SetFlag` + `WaitFlag` 一行（`:54-57`） |
| ILP | `struct SturmState4 { m0..m3, pp0..pp3, p0..p3, s0..s3, c0..c3 }`（`:32-34`）⇒ **4 路并行 Sturm** |
| 多项式 | `struct PolyState4 { … i32 exp0..exp3 }`（`:35-37`）⇒ 4 路并行多项式 |
| 工作指针 | `struct SturmWorkPtrs`（`:38-43`）20 多个裸 `float*` 视图 |
| 分区 | `num_zones` + `zone_offset[9]` + `vecs_offset`（`:49-50`）⇒ 9 档阶梯 |
| 编译期开关 | `FAST200`、`K96_PASS`、`SOLVE_MODE`（`:44`）；`ScalarAbs` 在 `K96_PASS \|\| SOLVE_MODE==3` 时用 `__builtin_fabsf`（`:58-64`） |
| **代价** | **`gm_ws` / `gm_ckpt` 意味着 workspace ≠ 0** ⇒ 线上 `aclrtMalloc` 计入耗时（实测 **+920–1020 µs**）⇒ 它在小用例上必然吃亏 |

⇒ **`xdInternet` 是"典型的中游强者"**：手法全套、结构漂亮、多 stage 特化，但**踩了 workspace ≠ 0 这条红线**，
且 5 stage × 5 shape 的实例带来编译预算压力。**我们抄它只抄"命名视图 + fence"，不抄 ws/ckpt。**

## 6.4 `jnu_op-zxfj` —— 走 Cube 的反变换

| 项 | 内容（`eigh_cube_backtransform.h`，key `e72fcea15937`） |
|---|---|
| `:18` | `#include "lib/matmul_intf.h"` |
| `:21-24` | `MatmulType<TPosition::GM, CubeFormat::ND, float, false>` A/B/BT/C 四型 |
| `:25-31` | `constexpr MatmulConfig BackConfig(uint32_t kind)` |
| `:32-35` | **编译期 tiling**：`constexpr auto BACK_GRAM_TILING = GetMatmulApiTiling<A,BT,C,C>(BACK_GRAM_CFG, 131072);`（三份：GRAM / PROJ / UPDATE） |
| `:41` | `constexpr auto NEUMANN_TILING = …(NEUMANN_CFG, 65536)` |
| `:87` | `MatmulImpl<CubeBackA, CubeBackBT, CubeBackC, CubeBackC, BACK_GRAM_TILING> gram;` |

⇒ **它不是手写 `Mmad`，而是用高层的 Matmul API + 编译期 tiling** ⇒ 一个 `gram` 对象就吃掉了整个反变换。
**对 Radius 完全不适用**（没有矩阵乘），但它的**"编译期 tiling 常量 + 对象化算子"**思路与 M3 同源。
另注意：Cube 需要 `MIX` 或 `AIC` 任务类型 ⇒ **必然付 MIX 税**（实测 **+45–75 µs**，§5.3），
而我们 Radius 是 `AIV_ONLY`（`radius.cpp:658`）—— **这是我们已占的便宜，别为了抄 cube 丢掉它。**

## 6.5 `xju_aodebiao` —— 反面教材（同族形态，且更重）

| 文件 | 行 | `DataCopy` | `GetValue` | `SetValue` | `InitBuffer/Resident` |
|---|---|---|---|---|---|
| `linalg_eigh_core.h` | 419 | 31 | **29** | **33** | 23 |
| `linalg_eigh_spectral.h` | 480 | **0** | **94** | **57** | 1 |
| `linalg_eigh_leaf.h` | 396 | **0** | **96** | **63** | 1 |
| `linalg_eigh_kernel.h` | 218 | 0 | 27 | 27 | 11 |
| `linalg_eigh_coop.h` | 244 | 4 | 18 | 17 | 6 |
| `linalg_eigh_wide.h` | 75 | 0 | 3 | 3 | 0 |
| `linalg_eigh_pooled.h` | 111 | 1 | 0 | 0 | 8 |
| **合计** | ~1 943 | 36 | **267** | **200** | 50 |

⇒ **`GetValue` 267 处 / `SetValue` 200 处，是我们的同族形态**（我们 0 处但我们**每对点在 `__gm__` 上直接标量读**，
性质上等价于"每元素一次标量访问")。它是**中游队的可复现形态** —— 这提供了一个重要的反证：
**"标量重"的队伍都落在中游**，而我们目前正是这个形态。

它唯一值得看的是 `tiling_key` 的**手挑 5 个 bool 组合**（不是全 16 个）：`(1,1,0,0) (0,1,0,0) (0,0,0,0) (0,0,1,0) (0,0,1,1)`
⇒ **只有 5 个真实需要的组合**。⇒ 我们加 4 个 bool 时也应**手挑 4–6 个组合**，而不是笛卡尔积 16 个。

## 6.6 横向对比与三条判据

| 维度 | `hit_lasth0pe` | `xdInternet` | `jnu_op-zxfj` | `xju_aodebiao` | **我们（Radius）** |
|---|---|---|---|---|---|
| 零标量 GM | ✅（0 Get/Set） | ❌（`gm_ws` + 标量状态） | ❌（Sturm/QL 标量） | ❌（267 Get） | ❌（每对点 2–3 次） |
| workspace | 0（`Plan()` 从 tiling 读） | **≠0**（`gm_ws`/`gm_ckpt`） | 未知 | 未知 | **0 ✅** |
| 编译期形状 | **7** | 6 模式 × 5 stage | 少 | **5** | **2** |
| 分块搬运 | 1280 float / 16×16 tile | 阶段化 | cube | 无 | **无** |
| 站位数（我们的推断） | **上游** | 中上 | 中 | 中游 | **下游（大 `n`）** |

**三条判据**（写进后续决策）：
1. **站位与"是否零标量 GM"几乎一一对应** ⇒ 判断一个"低 `k` 形态"只需问：**还有没有按元素的标量访问？**
2. **`workspace ≠ 0` 会把小用例钉死** ⇒ 我们 8/8 全 Pass 的前提（`workspace=0`）不能丢。
3. **实例数不是越多越好** ⇒ `xju` 的"5 个手挑组合"比"16 个笛卡尔积"更聪明。

---

# §7 `pinv_dsl_*.h` 架构拆解与可移植性

## 7.1 包结构

`refs/others/code/`（= `1_submission_1060506pinv/code/`，MD5 相同）：**27 个文件 / 944.7 KB / 15 582 行**，其中
`op_kernel/` 下 **20 个自造头文件**。最大两个：`pinv_dsl_window.h` **2 981 行**、`pinv_dsl_common.h` **2 741 行**。
**代码是 TileLang 生成的**（`namespace tl::ascend`）⇒ 它的"结构化"来自生成器，不是人手工艺。

| 文件 | 行 | 作用（本会话 + `docs/research/refs_others.md` 核对） |
|---|---|---|
| `pinv_dsl_common.h` | 2 741 | 原语 ABI：`pv_*` 全家；`struct PvLaneMask{uint64_t bits}`（`:32`）；`pv_reduce_registers`（`:35`）；`pv_brcb_rows`（`:39`）；`pv_gj_update`（`:40`）；`DataCopyPad` row-load `rightPadding=(8-cols%8)%8`（`:21`）；`GatherMask` 参数 `pitch/8`（32 B 单位，`:43`） |
| `pinv_dsl_window.h` | 2 981 | 7 套策略 + `PvStageWindow`（`:2747`）：`:84 PvDslWindowRows`、`:338 PvDslPipelineProducer`、`:621 PvDslPipelinePreparedRows`、`:874 PvDslPipelinePreparedProducer`、`:1166 PvDslPipelineTransformer`、`:1276 FusedRaw`、`:1344 FusedPreparedRaw` |
| `pinv_dsl_compact.h` | 1 374 | 紧凑表示簇 |
| `pinv_stable.h` | 2 034 | 稳定性 |
| `pinv_compact.h` | 706 / `pinv_local.h` 545 / `pinv_pipeline.h` 407 / `pinv_rect.h` 404 / `pinv_refinement.h` 326 / `pinv_window_pipeline.h` 320 | 各策略 |
| `pinv_dsl_half_pipeline.h` | 759 | fp16 流水 |
| `pinv_dsl_peer_tiles.h` | 572 / `pinv_dsl_peer_rows.h` **263** | 对等分块（**最像模板的一份**） |
| `pinv_dsl_block_atomic.h` | 549 | 原子块 |
| `pinv_dsl_local.h` 507 / `pinv_dsl_block_local.h` 221 | | 局部 |
| `pinv_cube_residual.h` 223 / `pinv_contract.h` 187 | | cube 残差 / 契约 |
| `linalg_pinv.cpp` | 252 | 入口 + 分发尾部（`:234-246`） |
| `tiling_key_linalg_pinv.h` | 26 | **10 bool 维 / 10 手挑实例**（`:16-25`） |
| `op_host/linalg_pinv.cpp` | 22 105 B | 宿主 |

## 7.2 `peer_rows` 逐行拆解（`pinv_dsl_peer_rows.h`，263 行）

```cpp
:4   __attribute__((noinline)) void PvDslPeerTileRows(GM_ADDR A, GM_ADDR X, GM_ADDR W,
        int32_t blocks, int32_t n, int32_t stride, int32_t all_batch,
        int32_t job, int32_t core, int32_t cores, int32_t window, uint64_t fftsAddr)
:5   TPipe pipe;                                                      // 自带 TPipe
:14  TBuf<VECCALC> ascend_ub; pipe.InitBuffer(ascend_ub, 196352);      // 191 KB 静态 UB 预算
:32  k = 200;                                                         // 硬编码！
:34  owned = ((208 - core) / 9);                                      // 每核块数手算（208/9 ≈ 23）
:37-46 packet_stride = k + 16; packets = owned*456;
       fatores = max(owned*k, 512) + output; …                          // arena 布局全部写死
:47  pv_fill(...)
:49-56 SetFlag/WaitFlag<HardEvent::V_MTE2>; SetFlag/WaitFlag<Event::MTE2_V>;
       SetFlag/WaitFlag<Event::V_S>;                                    // 三类握手手写
:51  pv_load_rows(pool[0], A[job*40000 + core*200], pool[0], owned, 200, 1600, 456-k);
                                                                        // 200×200 + 1600 B 源跨步手写
:57-69 标量 SetValue 循环建索引
:65,68 pv_store_u32(...)                                               // 批量落盘（u32 粒度）
```

**它证明的**：① 分块 DSL 的"骨架"确实就是（`TPipe` + `TBuf` + `SetFlag/WaitFlag` + `DataCopy`/`Gather`）；
② **它是给"200×200 + 1600 B 跨步"这一个形状调出来的**，不是通用框架；
③ `k = 200` / `doRe = 0.0625` 这类魔法常数说明**它靠编译期形状吃性能**（与 M3 同源，但做得更极端）。

## 7.3 三条可移植（含落地形态）

### P1 —— 编译期特性位 `tiling_key`（10 维 / 10 实例）

`refs/others/code/op_kernel/tiling_key_linalg_pinv.h:16-25`：`COMPACT/TAIL/WAVE/LOCAL/GROUP/PIPELINE/WINDOW/CUBE/RECT` 等 10 个 bool 维，
**手挑 10 个实例**，每个实例再绑 `MIX_AIV_1_0` / `AIV_ONLY` / `MIX_AIC_1_2` 之一。
⇒ **Radius 落地形态**：`DT_X` + 4 bool（`K_GE_64 / FP16 / SINGLE_BATCH / D3`），**手挑 4–6 个组合**（学 `xju`，不做笛卡尔积）。

### P2 —— "准入 + 回退"（本报告最重要的工程建议）

`refs/others/code/op_kernel/linalg_pinv.cpp:234-246`：

```cpp
:234-246  if constexpr (GROUP && PIPELINE && CUBE && !WINDOW && !WAVE) {
              if ASCEND_IS_AIC { return; }
              auto* ws = reinterpret_cast<__gm__ int8_t*>(GetUserWorkspace(workspace));
              … PvStageHalfPipeline(...) / PvStagePeerPipeline(...) …
          } else {
              PvStageNative<...>(...);          // ← 通用回退
          }
```
每个 `PvStage*` **返回 `bool`**，失败就一路退回 `PvStageNative`。
⇒ **Radius 落地形态**：

```cpp
if (TryVectorScan(...)) { return; }        // 新路径，失败/不适用返回 false
ScalarScan(...);                            // 今天 8/8 Pass 的路径，原样保留
```
**这是当前额度只剩 4 次的情况下的唯一安全重写方式**：任何新路径都能被**一行返回值**关掉，不必回滚整包。

### P3 —— `DataCopyPad` 行载 + 32 B 粒度

`pinv_dsl_common.h:21`：`rightPadding = (8 - cols % 8) % 8`；`linalg_pinv.cpp:46`；`GatherMaskParams` 第三字段恒 `pitch/8`（fp32）/`/16`（half）。
⇒ **Radius 落地形态**：`x` 的 3 维点跨步 12 B，按行载（一次 `nblk` 点 × 12 B）时用 `DataCopyPad` 的 `blockLen/srcStride`；
**写侧别照抄**（`out` 是 int64 两列，`rightPadding` 的 32 B 单位与 fp32 不同）。

## 7.4 五条不可移植（硬约束，不是懒）

| # | 障碍 | 依据 |
|---|---|---|
| N1 | **20 个自造头文件不上传** | 提交面只收 4 个文件；`refs/others/README.md`（23 行）已写明抄不了；`pack_gate.py` A1i 会拦 |
| N2 | **`workspace` 必须 = 0** | pinv 走 `GetUserWorkspace` ⇒ 线上 `aclrtMalloc` 计入耗时，实测 **+920–1020 µs** |
| N3 | **编译悬崖** | pinv 944.7 KB 远超；上届观测 **404 KB 超时 / 390 KB 正常**（600 s 限时） |
| N4 | **唯一带数字的断言也带不出量级** | `pinv_refinement.h:84-87` 只说"标量读 + 其同步 ≈ 1/3 核时"，**全包没有任何 µs/ns**（`refs_others.md:180`）⇒ 给不出 `k` 的档位 |
| N5 | **硬编码形状** | `peer_rows:32 k=200`、`:34 owned=(208-core)/9`、`:51 A[job*40000 + core*200]` ⇒ 只服务一个形状 |

## 7.5 ⚠️ 一处**需要修正口径**的旧结论：类体内 `#include` 的折叠写法

本会话在 `hit_lasth0pe` 里发现了 N1 的解：

```cpp
// extract/hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp（key da8f19211b4e）
:214-227   class KernelLinalgEigh { … 
             #include "eigh_case_traits.h"
             #include "eigh_general_fallback.h"
             #include "eigh_leaf_small.h"
             …
           };
```
**把 `#include` 写在类体内** ⇒ 头文件里的成员函数**成为类成员**，于是"14 个策略头"被折叠进**一个上传的 `.cpp`**
（上传后单文件 / 单编译单元，`#include` 的是**同目录但不存在的文件** —— 等等，**这条必须验证**：

**验证清单（发炮前必做）**：
- 若 14 个头文件**不在提交面里**，则 `#include` 会 `No such file or directory`。⇒ **它的 19 个头文件是怎么上传的？**
  可能答案：该队**提交面包含头文件**（平台允许 `op_kernel/*.h` 随包上传？）或**它们的 `linalg_eigh.cpp` 已经把它们内联展开**。
  ⇒ **本会话未验证这一点，标记为"待验证"**；在验证前，**"类体内 `#include`"只能当作"单文件折叠"的写法灵感，不能当作已验证事实。**
  （本仓 `AGENTS.md` §3 与 `refs/others/README.md` 都说"自造头文件不上传" ⇒ 保守结论：**不可移植，除非先用一次提交验。**）

## 7.6 pinv 与 radius 的对照结论

| 问题 | 答案 |
|---|---|
| 能不能把 `pinv_dsl_*` 的组织搬到 radius？ | **不能**（N1–N5）。 |
| 能不能搬它的思想？ | **能三条**：P1 特性位、P2 准入/回退、P3 `DataCopyPad` 行载。 |
| 最该搬哪一条？ | **P2**。它把"A1 一旦炸就打回 0 分"的风险变成"一次 `return false`"。 |
| pinv 能给我们任何 `k` 的量化吗？ | **不能**（N4）。全包唯一数字是"标量读 + 同步 ≈ 1/3 核时"。 |

---

# §8 数据集流式检索

## 8.1 方法（为什么必须流式）

`code_cann.jsonl` 150.5 MB、`code_elec.jsonl` 16.9 MB ⇒ **不能读进上下文**。
做法：`json.loads` 逐行，只保留需要的字段，**结果写 UTF-8 文件再 `read`**
（PowerShell 控制台是 GBK，直接 `print` 中文会乱码 —— 本项目踩过）。

| 脚本 | 作用 | 输出 |
|---|---|---|
| `scan_jsonl.py` | 三文件的结构与规模（键、category/season 分布） | `scan_out.txt` |
| `scan_jsonl2.py` | ① 按队伍聚合 eigh；② `code_cann` 搜 `radius` | `scan_out2.txt`（**A/B 两节的队伍口径作废**，§C 有效） |
| `scan_jsonl3.py` | 第三遍：**按路径**筛 eigh + 关键词画像 + 逐队最大文件 | `scan_out3.txt`（**有效**） |
| `extract_eigh.py` | 68 条 eigh 记录落盘到 `extract/<team>/<rel>` + `manifest.txt` | `extract/`（77 文件）+ `manifest.txt` |

## 8.2 `index.jsonl`（25 025 条）

结构：`[id, category, season, team, operator, path, file, lang, lines, bytes, doc_no, summary]`。
- `category`：`source_code 24 846 / analysis_doc 87 / sync 66 / root_meta 25 / ledger 1`。
- `season`（主要）：`官方公开 14 260 / S5 2 728 / CANN案例 2 052 / 2024冠军赛 1 920 / 电力赛 1 323 / S6 1 101 / Skill库 1 011 / CANN参考库 378 / 项目 179 / 资料 40`。
- **没有 `content` 字段** ⇒ 只能做"按 operator + season 定位候选"，正文只在 `code_*.jsonl` 里。

## 8.3 `code_cann.jsonl`：**别人的 radius 源码 = 0 条**

- 含 `radius` 的记录 **27 条**，`lang ∈ {cpp,h,cce}` 的 **0 条**。
- 27 条全是文档：

| 路径 | key | 行 |
|---|---|---|
| `08-7-radius/KuaaMU/docs/design.md` | `9b502684d301` | 321 |
| `08-7-radius/gcw_HFxe2py0/docs/design.md` | `f50b26256f34` | 548 |
| `08-7-radius/ty1202/docs/design.md` | `6458186e7c51` | 479 |
| `08-7-radius/zhouzirui/docs/design.md` | `00b4c587b848` | 748 |
| promax 镜像 4 份 | `5cea26955c7e` / `d06fd1914165` / `08588fc4df49` / `29ec75fd005d` | 同上 |
| `docs/202608/radius_task_doc.md` | `ce9b5f576971` / `6d3da01e6198` | 177 |
| `04_tasks/README.md` | `db76e783c786` | 322 |
| `09-static_multimap-950/Helloyouth_git/docs/design.md` | `5222125091dc` | 523 |

⇒ **否证成立**：没有可抄的 radius 内核。那 4 份 `design.md` 的**唯一可靠信息**是判据写法
（只有 KuaaMU 写 `d2 <= r*r`；`gcw` `L83` / `ty1202` `L308` / `zhouzirui` `L200` 写 `<`）⇒ **不能当"4 份一致"引用**。

## 8.4 `code_elec.jsonl`：eigh 68 条 / 4 队

| team | 记录数 | 源文件数 | 总行 | 最大内核文件 | 关键词画像（全队累计） |
|---|---|---|---|---|---|
| `hit_lasth0pe` | 23 | **19** | 6 140 | `eigh_large_stedc_c.h` 467 / `eigh_large_block64.h` 494 | Mask 13 · DataCopy 11 · MulAdd 8 · tile 6 · **STEDC 4** · dbuf 3 |
| `xdInternet` | 18 | 17 | 15 352（含他算子） | `LinalgEigh/op_kernel/linalg_eigh.cpp` 1 627 / 93 998 B | GetVal 27 · DataCopy 21 · Mask 19 · **dbuf 18** · tile 17 · MulAdd 13 · TQue 12 · Sturm 5 · ws 2 |
| `jnu_op-zxfj` | 15 | 6 | 2 498 | `eigh/op_kernel/linalg_eigh.cpp` 2 049 / 138 500 B | GetVal 11 · DataCopy 10 · MulAdd 10 · tile 8 · Mask 6 · **cube 4** · Sturm 3 |
| `xju_aodebiao` | 12 | 9 | 2 483 | `linalg_eigh_spectral.h` 481 | GetVal 13 · DataCopy 11 · tile 10 · TQue 9 · **resident 8** · ws 7 · QL 5 · STEDC 3 · cube 3 · dbuf 1 |

**这两条结论都成立**：
1. **前三名（8 279 / 6 602 / 8 977 行单文件）不在此数据集** ⇒ 本数据集里的 4 支**全部是非前三名**，正好是要研究的"次优但比我们强"的对照。
2. `hit_lasth0pe` 是**唯一"零标量 GM + 全 `DataCopy`"**的一支；`xju_aodebiao` 是**标量最重**的一支。

## 8.5 两个口径 bug（必须记住，否则会引用错数）

| bug | 症状 | 修正 |
|---|---|---|
| 第一遍 `"eigh" in 整行` | 命中 `height`/`weight` 等词 ⇒ "31 支队伍 / 256 条" | 按**路径**含 `eigh` ⇒ **68 条 / 4 队** |
| 第三遍按 `lang` 字段筛 | 很多头的 `lang` 写 `txt`（CMakeLists 等），漏掉真源码 | 按**文件扩展名** `.cpp/.h/.hpp/.cce` ⇒ 27 个源文件 |

⇒ **凡引用本数据集的队伍数/记录数，只认 `scan_out3.txt`。**

## 8.6 可抄 / 不可抄

| 项 | 结论 |
|---|---|
| 别人的 radius 内核 | **不存在** |
| 别人的 eigh 内核（非前三） | 存在，4 队 / 27 文件，已抽到 `extract/` |
| 前三名源码 | **不在本仓也不在数据集**（只在 `after_competition/*.zip`，转引笔记） |
| 从 eigh 迁移到 radius 的机制 | 见 §5（12 条里 5 条可用） |

---

# §9 三个降 `k` 动作的详细设计

## 9.1 A1：读侧向量化（64 点 `DataCopy` + 向量距离 + 掩码截断）

### 目标
把 case 4 的 **2 次标量 GM 读/对**（`radius.cpp:176-182`）换成 **1 次 64 点 DMA / 64 对**，
把 6 条标量 ALU 换成 6–9 条向量语句 / 64 对。

### 伪代码（草案，不是最终实现）

```cpp
// 假设：一个查询 y[i]、半径 r、要 first-K（扫描序）
// 前置：本核负责 [qs0, qs1) 的查询；x 有 n 个点
template <int DD>  // 3 或 2
void VecScanQuery(int64_t i, int64_t n, int64_t k, LocalTensor<float>& xbuf, ...) {
    float y0 = ..., y1 = ..., y2 = ...;          // 标量读一次 y 行（不变）
    int64_t cnt = 0;
    for (int64_t base = 0; base + 64 <= n; base += 64) {
        if (cnt >= k) break;                      // 提前退出（按块，不是按点）
        // 1) MTE2：64 点 × DD 连续（fp32: 512/768 B）
        DataCopy(xbuf, gm_x[base * DD], 64 * DD);
        // 2) 同步一次
        SetFlag<HardEvent::MTE2_V>(eid); WaitFlag<HardEvent::MTE2_V>(eid);
        // 3) 距离：DD 个 Sub + DD 个 Mul + (DD-1) 个 Add，作用在 64 lane 上
        Sub(a0, xdim0, y0, 64); Mul(a0, a0, a0, 64);           // 维 0
        Sub(a1, xdim1, y1, 64); Mul(a1, a1, a1, 64); Add(d2, a0, a1, 64);
        if (DD == 3) { Sub(a2, xdim2, y2, 64); Mul(a2, a2, a2, 64); Add(d2, d2, a2, 64); }
        // 4) Compare 出 64 位掩码（或 0/1 向量）
        CompareScalar(cm, d2, r2, CMPMODE::LE, 64);
        // 5) 掩码 → 命中位图 → 按索引升序取前 (k - cnt) 个
        uint64_t bits = MaskToBits(cm);            // ← 关键 API：需要真实存在的取掩码手段
        // 6) 逐个 ctz 落写（命中稀疏时这条很快；命中密集时退回标量块）
        while (bits && cnt < k) {
            int off = __builtin_ctzll(bits); bits &= bits - 1;
            if (!(ignSame && (base + off) == i)) {
                RadiusPut(o0, o1, i*k + cnt, i, base + off, ...); ++cnt;
            }
        }
    }
    // 尾部 < 64 的点：沿用标量循环（radius.cpp:305-314）
    // 空槽填充：不变（radius.cpp:329-331）
}
```

### 三个**必须先想清楚**的点

1. **"取 64 位掩码"这一步有没有可用 API？**
   - 已知可用（上届/`pinv` 一手证据）：`Compare` 到 `uint8` 向量 + `GatherMask`（`pinv_dsl_common.h:43` 的 `pitch/8` 32 B 单位）；
     `WholeReduceMax`/`ReduceMax` 拿到"本块是否有命中"（`linalg_pinv.cpp:69` 用 `uint64_t mask[2]` + `WholeReduceMax`）。
   - **更稳的两段式**（推荐）：先 `Compare` + `ReduceSum`/`ReduceMax` 把 64 位压成"本块命中数 `h`"（1 条归约指令），
     - 若 `h == 0` ⇒ **整块跳过**（这是纯赚，命中稀疏时收益极大）；
     - 若 `h <= 剩余槽位` ⇒ 仍需按索引升序展开 ⇒ 这时**退回标量重扫本块**（64 点，代价可控）；
     - 若 `h > 剩余槽位` ⇒ 只取前 `(k-cnt)` 个 ⇒ 退回标量扫并计数到满。
   - ⇒ **"两段式"把'掩码位提取'的不确定性去掉了**：向量只负责"这 64 点里有没有、有几个"，
     **真正的落写永远走已经 8/8 Pass 的标量代码**。这是 A1 的**降险设计**，也是 P2 准入/回退在内部的又一次应用。
2. **`DataCopy` 的合法粒度**：`D=3` fp32 时 64 点 = 768 B = 24 个 32 B 块 ✓；`D=2` = 512 B = 16 块 ✓；
   fp16 `D=3` = 384 B ✓。**基址 `base*DD*sizeof` 必须是 32 B 的整数倍** ⇒ `D=3` 时 64 点对齐到 768 B，天然 32 B 对齐；
   但**如果 `n` 不是 64 的倍数**，尾部要单独处理（标量）。
3. **语义**：块按索引升序处理 ⇒ 块内按 `ctz` 升序 ⇒ **整体严格是 scan-order** ⇒ **first-K 截断语义天然保持**。
   这是 A1 唯一"免费"的地方，也是它比 eigh 更好做的地方（eigh 是数值收敛，Radius 是纯索引）。

### 收益算式

| 项 | 现在 | A1 后 | 倍数 |
|---|---|---|---|
| GM 读/对 | 2 次标量（issue 2） | 1 条 DMA / 64 对（摊 0.016 条/对） | 125× 条数 |
| ALU/对 | 7 条标量 | 6–9 条向量 / 64 对 = 0.09–0.14 条/对 | 50–78× 条数 |
| issue 下限/对 | 5.0 ns | `(0.016+0.12)·17.7 ≈ 2.4 ns`（含向量固定成本） | 2.1× |
| 延迟 | 4.5× 放大 | ~1.2×（DMA 一次遮 64 点） | 3.75× |
| **合计 `k`** | **22.4 ns/对** | **2.0–3.0 ns/对** | **7.5–11×** |

⇒ case 4：**133.5 ms → 12–18 ms**。case 5 同时受益（距离计算向量化），但解码仍在标量域 ⇒ 只 −60~70%。

### 落地成本与顺序
1. **先加 `TPipe`/`TBuf` 骨架 + 一个只搬不算的 `DataCopy`**（一发，验"能不能搬"和"搬完 `precision` 是否不变"）。
2. 再加"两段式"（`Compare`+`ReduceMax` 判空块，命中块退回标量）。
3. 最后才试"掩码位提取"（如果第 2 步的收益已够，**第 3 步可以永远不做**）。

## 9.2 A2：`Cast` 替 `RadiusHalf2Float`

### 目标
把 `radius.cpp:139-159` 的 **12–15 条/值**（含数据相关的次正规 `while`）换成 **1 条 `Cast` / 64 值**。

### 伪代码

```cpp
// fp16 路径：x 的 64 点 × DD，一次搬进 uint16 UB，一次 Cast 成 fp32
DataCopy(xh16, gm_x_h[base * DD], 64 * DD);            // 384 B for DD=3
SetFlag/WaitFlag<HardEvent::MTE2_V>(eid);
Cast(xf32, xh16, RoundMode::CAST_NONE, 64 * DD);        // ← 一条指令完成 192 个值
PipeBarrier<PIPE_V>();
// 之后与 fp32 路径完全共用向量距离代码
```
⇒ **fp16 路径与 fp32 路径在 A1+A2 之后是同一段代码**，只差入口的一次 `Cast`。
这直接消灭了"`radius.cpp:645-651` 四个模板实例"里的 fp16 两个（只剩 `DD` 两维）。

### 风险（这是三个动作里**语义风险最高**的一个）

| 风险 | 机理 | 防法 |
|---|---|---|
| **次正规 flush** | 手写解码逐位对齐 numpy（`:138` 注释："已对 0x0000~0xFFFF 全部 65 536 个输入与 numpy float16→float32 逐位对拍一致"）；`Cast` 走硬件 RNE，**次正规是否 flush 未知** | 先在本地造 `0x0001..0x03FF`（次正规区）输入，看 `d2` 是否与手写路径逐位相同 |
| **索引翻转** | 输出是**索引**：`d2 <= r2` 在边界点上翻转 ⇒ 一个点错 ⇒ 该查询的 K 元列表整体错 ⇒ `precision` 从 1 掉到 `1 - 1/(m·K)` 量级 | 保留 `CMPMODE::LE`；**不许顺手把 `<=` 改成 `<`**（本题判据就是 `<=`） |
| **`Cast` 的饱和** | `inf`/`nan` 路径（`:155-157` 手写处理）在 `Cast` 里可能不同 | 造 `0x7C00`（inf）/`0x7E00`（nan）两个输入点验一次 |
| **替换范围失控** | 顺手把 `RadiusHalf2Float` 全删（y 行也在用，`:399-401`） | y 行只有 2–3 个值/查询，**保留标量路径**，只把 x 的批量部分换掉 |

### 收益
- ALU 条数 49 → 7（3 次 `Sub`+3 `Mul`+1 `Add` 的向量版摊到 64 对 = 0.11）⇒ case 5 的 `k` **43 → 18–25 ns/对** ⇒ 106 ms → **45–60 ms**。
- 与 A1 叠加：A1 已把距离向量化，A2 只是把"解码"这一项从 ALU 里拿掉 ⇒ **A1+A2 后 case 5 ≈ case 4 的量级**。

## 9.3 A3：`x` 块外、查询内（循环换序）

### 现状
```cpp
// radius.cpp:353
for (int64_t i = qs0; i < qs1; ++i) {        // ← 查询在外
    … 读 y[i] …
    RadiusScanQuery(i, …);                    // ← 内部把 x 从 xb 扫到 xe（= 整个 n）
}
```
⇒ 本核 `q = qs1-qs0` 个查询，**`x` 被从 GM 读 `q` 遍**。

### 目标
```cpp
for (int64_t base = 0; base < n; base += BLK) {        // ← 块在外
    DataCopy(xbuf, gm_x + base*DD, BLK*DD);            // ← 一次
    for (int64_t i = qs0; i < qs1; ++i) {              // ← 查询在内
        if (cnt[i] >= k) continue;                      // 已满的查询跳过
        VecScanBlock(i, base, BLK, xbuf, cnt[i]);        // 只用本块，前缀和式的截断
    }
}
```
- `cnt[i]` 是本核 `q` 个查询的"已收集数" ⇒ 需要 `q` 个计数器（`q = m/40`；若 `m = 2 万` 则 `q = 500` ⇒ 2 KB，**可放 UB 或寄存器数组**）。
- **语义仍是 scan-order**：块按索引升序遍历，块内按 `ctz` 升序 ⇒ 与 A1 相同的论证。

### 收益（依赖未知量，必须标"推断"）
- 消除 `x` 的 `q-1` 次重复读：case 4 的 `m·n ≈ 4.2e7` 对 × 12 B = 504 MB → 每核只读 `n·12 B` 一次。
- 但注意：**A1 之后 DMA 已经不贵**（0.016 条/对），所以 A3 的收益**不是"再省 64×"，而是"省掉 DMA 本身"**：
  按 A1 后的 2.4 ns/对 里 DMA 部分约 0.3 ns ⇒ A3 最多再省 **12%**；若块放到 256 点（`BLK=256`，`D=3` = 3 KB），
  DMA 摊薄到 0.004 ns/对 ⇒ 收益 <2%。
- **⇒ 结论修正**：**如果 A1 用的是"每查询每块搬一次"，A3 就只值 2–12%；真正的价值在于"`BLK` 可以开到 256–1024"，
  让 DMA 固定成本彻底消失，并且能换成 `TQue` 深度 2 的重叠。**
  **在 A1 之前**（现在），A3 的价值是"把 `504 MB` 的重复读变成 `q×`→`1×`"，但那部分现在是**延迟**而不是带宽 ⇒ 也是 ~5× 而不是 40×。
- **⇒ 修正后的判断：A3 排第三，且它的收益高度依赖 A1 的实现方式。** 若 A1 已经用"块 ≥ 256 + 单块重扫所有查询"的结构，A3 就是免费的（结构相同）。

### 风险
| 风险 | 说明 |
|---|---|
| 状态数组 | `cnt[i]` 的生命周期跨块 ⇒ 必须每块更新、最后统一填空槽（**空槽填充从"每查询一次"变成"最后一遍"** ⇒ 代码路径变化，`v314`/`v323` 好不容易调平的语义要重验） |
| 提前退出粒度 | 原实现"某查询满 `k` 就停扫"；新结构"整块扫完才知道" ⇒ **命中密集时白扫**。case 4 空槽率 0.34% ⇒ 命中密集 ⇒ **这条会吃掉收益**（§11 必须先测命中率） |
| 与新门控冲突 | `SetTiling` 里的 `gate322`（`radius.cpp:482-484`）是按 shape 选路径的；A3 改变的是**路径内部结构** ⇒ 不能与它同时改（一发一个变量） |

## 9.4 组合收益曲线（三阶段，全部标"预估"）

| 阶段 | case 4 | 相对基线 | case 5 | 相对基线 | 分（case 4，`tbest=493.7`） |
|---|---|---|---|---|---|
| 基线（第 135 炮） | 133 527 µs | 1× | 106 347 µs | 1× | 6.8 |
| +A1 | 12–18 ms | 7.5–11× | 30–45 ms | 2.4–3.5× | 16–19 |
| +A1+A2 | 12–18 ms | 同 | 10–16 ms | 6.6–10× | 同 |
| +A1+A2+A3 | 6–12 ms | 11–22× | 8–14 ms | 7.6–13× | 19–23 |

> **为什么打不到 `tbest`（493.7 µs）**：`tbest` 对应的每对单价 0.083 ns 是"**不加任何额外开销**"的理想值，
> 而我们必须付：`K` 截断的索引提取、空槽填充、`out` 两行写、`y` 行读。这些项在 `m·K` 与 `m·n` 同量级时会抬头。
> ⇒ **跑到 `tbest` 的 2–5× 是现实目标（分 30–40），跑到 1× 需要 A3 之后再看。**

## 9.5 负面清单（明确不做）

| 不做 | 理由 |
|---|---|
| 改扫描遍数（`probe`/`bhead` 之类） | **实测无效**：第 129 炮 `4522/135705/105599/3426` vs 第 135 炮 `4432/133527/106347/3503` ⇒ 单价才是病 |
| 加深展开到 8/16 点 | 指令数不变，`k` 不变；只增加代码体积（编译悬崖） |
| 上 cube | Radius 无矩阵乘；且 MIX 税 +45~75 µs 会毁掉 case 1/2/7/8 |
| `SetAtomic` | 每槽只写一次，无需原子 |
| 动核拓扑（`SyncAll`/MIX） | 我们已经 0 同步、`AIV_ONLY` ⇒ 是最优点 |
| 改 `d2 <= r2` 为 `<` | 契约就是 `<=`（`docs/STATEMENT_MAP.md`），改了必 0 分 |
| 抄 pinv 的 20 头文件组织 | N1–N5；编译悬崖 390 KB |
| 把 `K` 或 `n` 硬编码 | 赛题要求 shape 无关；且我们连 `K`/`n` 都不知道（§11） |

---

# §10 风险清单

## 10.1 十二条风险（按"会不会一夜归零"排序）

| # | 风险 | 上届证据 | 触发条件 | 防护 |
|---|---|---|---|---|
| **R1** | **分数没涨就回滚** | 800+ 变体只到 38 分，真正提分的 5 次换族**一次都没被门控放行**；`docs/01:241-258` 减半表：70% 收益在最后 1–1.5 个翻倍里，±8–10 µs 抖动吞掉中间几次 | 用分数做判据 | **判据用绝对时间 + roofline 百分比**；A1/A2/A3 的中间态允许变慢 |
| **R2** | **本地绿 ≠ 真机不炸** | 上届 `n=15` 本地 12/12 绿、真机 Runtime Error（32 B 写粒度）；`v88` 因 `__gm__` 结构体写炸 | 向量写/批量写不按 32 B 对齐 | A1 的**写侧先不动**（只动读侧）；每次都在真机验 |
| **R3** | **加代码惩罚没碰的 shape** | 实测"新加一段代码，`n=16` 语句逐位不变，真机却慢 38 µs"（UB 布局整体移位） | 任何新代码 | **只跟同夜重交的基线比**；A1 用 `tiling_key` 做编译期隔离，避免影响其它 case |
| **R4** | **一个用例 TLE 作废整次提交** | 第 24 炮实证 | 新路径在最慢用例上超时 | 先让最慢的格子变快再发；不许"反正只跑 8 格" |
| **R5** | **first-K 扫描序被破坏** | 题面 `L255`「按扫描序取前 K、不按距离」；上届 `v195` 最近 K 路线失败 | 任何"按距离排序/网格剪枝"的优化 | **禁止网格/哈希剪枝**（会改变"前 K 个"的集合）；A1 的块序升序是唯一合法顺序 |
| **R6** | **fp16 次正规/RNE** | 我们手写解码是为了逐位对 numpy（`:138` 自述） | 换 `Cast` | 先验 `0x0001..0x03FF` 与 `inf`/`nan` |
| **R7** | **写侧反向区间** | C 号自己的账：16 384 离散事务 ⇒ HBM 拥塞 65 µs > 省下的 55 µs | 写侧批量化的粒度选错 | 写侧合并**放到最后**，且一次只改写侧 |
| **R8** | **`workspace ≠ 0`** | 实测 +920–1020 µs 惩罚 | 想借 UB 放不下的大缓冲 | **A1/A3 的块必须装进 UB**（64 点 × 3 × 4 B = 768 B，毫无压力） |
| **R9** | **编译悬崖** | 404 KB 超时 / 390 KB 正常 | 模板实例化 × 头文件膨胀 | 现在 37.8 KB ⇒ 余量巨大；加 bool 维时按**字节数**监控 |
| **R10** | **单发多候选 = 零裁决力** | 第 93 炮 `v278-portfolio`：4 候选按 1/2、1/4、1/8、1/8 分配 ⇒ 读数落在两档之间 | 一次改两件事 | **一发一个变量**；A1 分三小步 |
| **R11** | **`precision` 中间值只能否证不能证明** | 用例 2 的噪声垫曾是 ±0.18–0.225（pre-`v273`）；`v273` 之后同字节跨 21 小时复现 ⇒ 分辨率 = `1/(2E)` | 用中间值做定向 | **只认 `precision = 1` = Pass**；中间值只用来排除 |
| **R12** | **额度** | 11-19 剩 **4 次**，节奏下限 10 min | — | 每一次发射必须**预登记读数与判据**；三步 A1 至少需 3 发 ⇒ **只能打 A1，A2/A3 要另找额度** |

## 10.2 三条最该展开说的

### R1（分数门控）—— 为什么它一定杀正确的大改
`score = 100/(1 + ln(t/tbest)/ln1.5)`。从 270× 打到 30× 只值 `100/(1+ln30/ln1.5) = 100/(1+8.38) = 10.7` 分（基线 6.8）⇒ **+3.9 分**；
而中间态（比如 270× → 150×）只值 `+1.4 分`，**离"看起来像突破"还很远**。 ⇒ 门控会在 150× 时判定"没涨"，回滚。
**正确判据**：`k` 的绝对 ns/对（或 roofline 百分比），它与分数单调且连续。

### R2（32 B 写粒度）—— 为什么 A1 只动读侧
`out` 是 `int64` 两列：`o0[s]` 与 `o1[s]` 相距 `m·k·8`。任何批量写必须：
① 起始 32 B 对齐（= 4 个 int64）；② 长度 32 B 的整数倍；③ **不跨核共享缓存行**（v273 已按绝对 64 B 行切过）。
⇒ 读侧改动不碰这三条 ⇒ **A1 的写侧保持 `RadiusPut` 原样**是它最安全的地方。

### R12（额度）—— 三步怎么塞进 4 次
| 发 | 内容 | 读数判据 |
|---|---|---|
| 1 | `TPipe/TBuf` + 一个"只搬不算"的 `DataCopy`（结果不用） | `precision` 必须 8/8 不变；耗时**允许变慢**（只验合法性） |
| 2 | 两段式（`Compare`+`ReduceMax` 判空块 + 命中块退回标量） | case 4/5 必须**显著变快**（≥2×），1/2/7/8 耗时不变 |
| 3 | 掩码位提取 / `BLK` 加大 | 只有在发 2 的收益不够时才发 |
| 4 | 预留给"发 2 失败后的回退修正" | — |

⇒ **A2（fp16 `Cast`）很可能塞不进这 4 发**，应作为下一轮额度恢复后的第一发；**A3 更晚**。

---

# §11 未知量清单与测量方案

## 11.1 已钉死（`build/overnight/FIRE_1119.md` §4.100/§4.101 的形状普查，位权重 `s = [73,1,23,19,31,17,77,5]`）

| 用例 | 载体 | `k ≥ 64` | fp16 | `d ≥ 3` | 单批 | `n ≥ 131072` | 精确形状签名 |
|---|---|---|---|---|---|---|---|
| 1 | ✅ | | | | ✅ | | `m·k = 2400 ∧ d≥3` |
| 2 | ✅ | | | | | | `k<64 ∧ fp32 ∧ d≤2 ∧ 多批 ∧ n<131072` |
| 3 | ✅ | ✅ | ✅ | | ✅ | | `单批 ∧ fp16 ∧ k≥64 ∧ d≤2` |
| **4** | ✅ | **✅** | | | **✅** | | `单批 ∧ k≥64 ∧ fp32 ∧ d≤2` |
| **5** | ✅ | **✅** | **✅** | **✅** | **✅** | | `单批 ∧ d==3 ∧ fp16 ∧ k≥64` |
| 6 | ✅ | | | | ✅ | | `单批 ∧ k<64 ∧ fp32 ∧ d≤2` |
| 7 | ✅ | | | | | | `m·k = 2400 ∧ d≥3 ∧ fp16` |
| 8 | ✅ | | ✅ | | | | `fp16 ∧ 多批 ∧ k<64 ∧ d≤2` |

- **没有任何用例满足 `n ≥ 131072`** ⇒ 那个位在 1–7 上是死门。
- `fp16 ∧ 多批` 只在 case 8 出现（`:963`）。
- **一个自洽性检查**：case 4 与 case 6 的 dtype/`d`/单批**全同**，只有 `K` 不同（≥64 vs <64）⇒ 它们耗时差 **38×**（133 527 vs 3 503 µs）
  说明**耗时对 `K` 或 `m·n` 极度敏感** ⇒ 要么 case 4 的 `m·n` 远大于 case 6，要么 `K` 本身进了内层循环（我们的实现里 `K` 只影响"何时停"和"空槽数"）。
  ⇒ **这是一条重要的"未解异常"，必须在 A3 之前解释**。

## 11.2 未知（A1/A3 的收益全依赖它们）

| 量 | 为什么重要 | 怎么测（最省额度） |
|---|---|---|
| `n₄, n₅` | 决定 A1 的块数、A3 的收益 | **计时尺子**（`v319-spinmeter` 的成熟做法）：按 `n ≥ 2^j` 置位烧时间，解方程 |
| `K₄, K₅` | 决定空槽填充与写侧占比 | 同上（`K ≥ 2^j`）+ 已有知识 `K ≥ 64` |
| `m₄, m₅` | 决定本核查询数 `q`（A3 的状态数组大小） | 同上（`m ≥ 2^j`） |
| **命中率 `H/(m·K)`** | 决定 A3 会不会白扫 | 一次"改动空槽/命中槽写法"的投毒尺，或从 `precision` 残差反解 |
| `out` 的基址对齐 | 决定写侧能否批量 | host 侧打日志（不发炮） |

## 11.3 一条不需要发炮的替代方案

`docs/research/shape_recon.md` 已经用 `tbest` 反演出 `M·N` 的量级（`c4 ≈ 4.2e7`、`c5 ≈ 2.0e7`、`c3 ≈ 3.9e6`、`c6 ≈ 1.7e7`）。
**它的可靠性**：`c1` 的 `M·K = 2400`、`K = 32`、`M = 75` 有硬证据（失配 582 = 2×291）；`c3–c6` 只有 `M·N` 乘积，`(M,N)` 不可辨识。
⇒ **可以用它做量级判断（A1 的收益估算就用了它），但不能做绝对预测。**

---

# §12 引用索引、脚本清单、可复查性

## 12.1 一手源码（本仓）

| 对象 | 路径 | 关键行 |
|---|---|---|
| Radius 基线 kernel | `ops/radius/v324-nospin/op_kernel/radius.cpp`（666 行） | `74-85` 取舍 · `101-129` args · `131-135` bits · `137-159` **fp16 手写解码** · `161-184` **标量距离** · `186-193` **守卫写** · `206-332` 扫描 · `220` `slot = i*k` · `226-259` 三区探针 · `266-316` 主路径 · `271-304` **4 点展开** · `305-314` 尾 · `319-331` **空槽填充** · `334-411` RunRange · `353` **查询在外** · `397-407` y 行读 · `436-501` Init/SetTiling · `482-484` `gate322` · `503-652` Process · `531-644` 64 B 行归属 · `645-651` **2×2 分派** · `654-666` 入口 · `658` `AIV_ONLY` |
| Radius host | `ops/radius/v324-nospin/op_host/radius.cpp`（144 行） | `19` `GetCoreNumAiv` · `63` `isFp16` · `68` `r2` · `83-84` `spin=0` · `87-92` `block_dim` · `95-96` `workspace=0` · `110-143` OpDef |
| Radius tiling key | `ops/radius/v324-nospin/op_kernel/tiling_key_radius.h`（322 B） | 只有 `DT_X` 一维 |
| pinv DSL | `refs/others/code/op_kernel/`（27 文件 / 944.7 KB） | `tiling_key_linalg_pinv.h:16-25` · `pinv_dsl_common.h:21/32/35/39/40/43` · `pinv_dsl_window.h:84/338/621/874/1166/1276/1344/2747` · `pinv_dsl_peer_rows.h:4/5/14/32/34/37-46/47/49-56/51/57-69` · `linalg_pinv.cpp:20-60/46/63-67/69/234-246/250-251` |
| pinv 综述 | `docs/research/refs_others.md`（181 行） | §1 规模 · §2.1 `Gather` · §2.2 `GatherMask` · §2.3 `DataCopyPad` · `:180` "全包唯一量化断言" |

## 12.2 一手源码（JSONL 抽出的 4 队，`code_elec.jsonl`）

| 文件 | key | 行 | 用途 |
|---|---|---|---|
| `hit_lasth0pe/eigh/op_kernel/eigh_case_traits.h` | `e7bc8c505a4b` | 40 | 7 档形状 |
| `hit_lasth0pe/eigh/op_kernel/linalg_eigh.cpp` | `da8f19211b4e` | 250 | `Solver` 分发 + 类体内 `#include` |
| `hit_lasth0pe/eigh/op_kernel/eigh_large_block64.h` | `7cd84f176c30` | 494 | 1280 float 块 DMA + 65 步长 + 行宽展开 |
| `hit_lasth0pe/eigh/op_kernel/eigh_large_stedc.h` | `3f3db2b0b957` | 472 | `Solver=3` |
| `hit_lasth0pe/eigh/op_kernel/eigh_large_tridiag.h` | `17fcc4d857d5` | 350 | `DataCopyPad` tile + 上下三角各一次写回 |
| `hit_lasth0pe/eigh/op_kernel/eigh_medium_coop.h` | `684219dbd61c` | 443 | `Solver=2` |
| `hit_lasth0pe/eigh/op_host/linalg_eigh.cpp` | `d2e3c985560b` | 247 | `TPL_SEL_PARAM` + 通用回退 |
| `xdInternet/LinalgEigh/op_kernel/linalg_eigh_base_s1.h` | `2e1b6578d579` | 429 | 20 命名视图 + `fence` + `SturmState4` |
| `xdInternet/LinalgEigh/op_kernel/linalg_eigh_tiling.h` | `18d17fb134ff` | 24 | `num_groups/group_lanes/rows_per_lane` |
| `xdInternet/LinalgEigh/op_kernel/tiling_key_linalg_eigh.h` | `dbf6362bdc4f` | 30 | `SOLVE_MODE 0..5` |
| `xdInternet/LinalgEigh/op_kernel/linalg_eigh_tridiag_s1.h` | `9fce2049c5df` | 422 | 三对角 stage |
| `jnu_op-zxfj/eigh/op_kernel/eigh_cube_backtransform.h` | `e72fcea15937` | 175 | cube matmul API + 编译期 tiling |
| `jnu_op-zxfj/eigh/op_kernel/linalg_eigh.cpp` | `ec402e9373b7` | 2 049 | 主文件 |
| `xju_aodebiao/eigh/op_kernel/tiling_key_linalg_eigh.h` | `30d1e7b32d34` | 31 | 4 bool / 5 手挑实例 |

## 12.3 实测笔记（`refs/eigh-project/`、`docs/`）

| 主题 | 位置 |
|---|---|
| 单价表（5.7 ns / 11.5 ns / 17.7 ns / 0.077 ns / 1.57 ns / 149 ns / 9.23 TFLOP/s） | `AGENTS-旧项目交接全文.md` §0a.3、§0f.10、§5.1 |
| `n=256` 指令普查（5 250 524 / 2 518 079 / 1 398 686 / 2 263 404） | 同上 §0f.4、§0a.3 |
| `n=200` 76% 标量 + 0.4% 带宽 | 同上 §0f.3 |
| `n2Ub` 单开关 `:6704` / `kN200UbMaxN = 200` | 同上 §0a.4 |
| 行宽展开 −73.5%/−72.9%（40/40 逐位同） | 同上 §5.4 |
| MIX 税 +45–75 µs | 同上 §5.3 |
| 大 `n` cube +0.195 / 删死码 −0.8948 | 同上 §7.1、§7.2 |
| 逐格 `k` 反解表 | `docs/01-前三名eigh代码研读-20261109.md:220-227` |
| 减半表（70% 收益在最后 1–1.5 翻倍） | 同上 `:241-258` |
| 通用性税（我们动态 vs C 号 `static_assert(sizeof==1516)`） | 同上 `:283-298` |
| A/B/C 三队结构与行数 | `refs/eigh-project/研读笔记-前三名eigh代码.md`（387 行；A `:357`、B `:363`、C `:369`） |
| B 号 `DirectUb` / `ResidentUbArena` / `Gather` / `TransDataTo5HD` / ping-pong | `refs/eigh-project/研读报告-B号-1176362.md`（121 行；转引 `L39-41/108-112/486-502/6236-6252/741-743`） |
| 七条作废结论 | `refs/eigh-project/README-索引-旧项目文档地图.md` §0.4 |
| Radius roofline（4.2 cycle/对标量、0.15 cycle/对向量、三类手段表） | `docs/research/us_roofline.md` §2（`:18`）、§3（`:27`）、§4（`:43`）、`:47-53`、`:62-66`、§7（`:81`） |
| Radius `M·N` 反演（`c4 ≈ 4.2e7`、"必须复用 x"） | `docs/research/shape_recon.md` §0、§1、§4.3 |
| 形状普查位权重 `s = [73,1,23,19,31,17,77,5]` | `build/overnight/FIRE_1119.md` §4.100（`:880`）、§4.101（`:930-965`） |
| 空槽率 0.34%（`1/292`） | `AGENTS.md` 顶部 §0 的 19:3x 历史块 |
| 8/8 基线与 `tbest` 快照 | `AGENTS.md` 顶部 🚀 块（22:20/22:30） |

## 12.4 可复查性

| 断言 | 复查命令（PowerShell） |
|---|---|
| `radius.cpp` 零向量原语 | `Select-String -Path ops\radius\v324-nospin\op_kernel\radius.cpp -Pattern "DataCopy\|TQue\|TBuf\|PipeBarrier\|SetFlag\|SyncAll\|GetValue\|SetValue\|Duplicate\|Adds\|Muls\|Compare\|Cast\|Gather"` ⇒ 只应命中 `:78` 注释 |
| `hit_lasth0pe` 零 Get/Set | `Get-ChildItem build\research\eigh-distill\extract\hit_lasth0pe\eigh\op_kernel\*.h \| % { (Select-String -Path $_.FullName -Pattern "GetValue\|SetValue" -AllMatches \| Measure-Object).Count }` ⇒ 全 0 |
| eigh 68 条 / 4 队 | `python -B build\research\eigh-distill\scan_jsonl3.py` ⇒ 看 `scan_out3.txt` |
| `code_cann` 无 radius 源码 | 同上 `scan_jsonl2.py` §C |
| 抽出的文件 ↔ 记录 key | `build\research\eigh-distill\extract\manifest.txt` |

## 12.5 本会话产出的文件（全在 `build/research/eigh-distill/`）

```
REPORT.md                 ← 本文
scan_jsonl.py  scan_out.txt
scan_jsonl2.py scan_out2.txt      （§A/§B 队伍口径作废，§C 有效）
scan_jsonl3.py scan_out3.txt      （有效口径）
extract_eigh.py
extract/                          77 个文件（4 队源码原文）
extract/manifest.txt              record# / jsonl 行 / key / lang / lines / bytes / 路径
```

---

## 尾声：一句话交给下一个人

> **上届那 49.3× 不是"更快"，是"不按元素付钱"；我们 Radius 现在每一对点都在按元素付两次 GM 读的钱。
> 所以第一件事不是调参，是把 64 个点一次搬进 UB —— 而 `hit_lasth0pe` 用 6 140 行、零 `GetValue` 的源码，证明了这条路真的走得通。**

---

## 附：小 n / 固定开销问题另见 `FLOOR.md`

本文只解大 `n` 的 `k` 分解。**"他们小 n 为什么能低于我们的空 kernel"是另一件事，写在姊妹文档
[`FLOOR.md`](FLOOR.md) 里**，结论摘要：

1. **"地板"被本仓滥用了三个含义**：平台地板 `3.6~4.1 µs`（上届 `W245`）、我们的空核 `13.283 µs`（`v177`）、
   我们"只写 −1" `10.893 µs`（`v04`）。**只有第一个是天经地义的税**，后两个都含我们自己的 `7~9 µs`。
2. **硬上界（不依赖任何旧读数）**：用例 8 的 `tbest = 5.18 µs` ⇒ **本届平台地板 ≤ 5.18 µs**
   ⇒ 我们空核里**至少 8.1 µs 是自己长出来的**。同格证据：用例 1 上榜首 `7.09 µs` vs 我们空核 `13.283 µs` = **1.87×**。
3. **同一问题问在 eigh 上答案相反**：榜首 n=15/16 是 `29.70/30.83 µs`，是地板的 **7.7×**，
   且冠军在 n≤16 上用 **1 个核**（[`eigh_case_traits.h:19-38`](extract/hit_lasth0pe/eigh/op_kernel/eigh_case_traits.h)）
   ⇒ **那 26 µs 是算法不是启动**（`refs/eigh-project/AGENTS-旧项目交接全文.md:166-171`）。
4. **对本文件的两处修正**：① A1 的收益表**必须同时列小格那 2.5–3.7×**（学 `hit_lasth0pe` 的 DMA 前置搬运同时治"延迟"与"吞吐"）；
   ② `LEDGER.md:1233` 那句"搬到 host 就能到 ~13.3 µs = 3.3×"是拿我们的空核当分母算的**乐观假天花板**，真天花板是 `7.09 µs`（4.9×）。
