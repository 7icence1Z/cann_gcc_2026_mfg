# v2032-csr-sortpool —— 大跃升第 1 发：CSR 格首排池（`Sort32` + 两级 `MrgSort`）

- **sid = 未发**
- 血统：判题基准 = `v2031-big-leap`（8/8 Pass，`op_kernel/radius.cpp` md5 `3abbeda4 03b944f5 a8fc1d89 c0d9847c`，361 493 B）；
  **实现基准 = `v2030-split-c2`**（`ce7561f7 6646672d`，360 640 B）。理由见 §1。
- 本包 md5：kernel `93978518 480c6b46 5a91cf06 2ef8b110`（359 303 B）／host `7183ffb1ed4a2699`（18 571 B，
  **与 v2030 逐字节相同**）／tiling `1036a15004028cf2`（1 562 B）／tiling_key `afada4ae46bf3485`（3 430 B）。
- **4 个上传文件合计 382 866 B**（父包 385 879 B，−3 013 B）；`\r\n` = 0；`workspace_bytes = 0` 未改。

---

## 1. 为什么实现基准是 v2030 而不是 v2031（不是第二个变量）

v2031 的 8/8 Pass 里混着**三条本次要撤销的负轴**和**两条要保留的正轴**。撤销负轴只能回到 v2030 的主体，
所以本包 = v2030 主体 + v2031 的两条正轴（**逐字**前向移植，用 `build/_v2032_build.py` 从
`git diff --no-index` 的 hunk 里按行号挑，只挑 7 个 hunk）：

| 方向 | hunk（old-start） | 处置 |
|---|---|---|
| **c6 P1a** `RadiusUbDirect` 的 `rowJ` 迁 `uROWJ` + `uEnd 179712→183808`（254.1→236.3 µs，−17.8 µs） | `-3701 -3796 -3900 -3945` | **保留（移植）** |
| **µs4 止血** 撤销 `uniWin`（`by==1 ∧ px[0]==0`），恢复严格 `bx == 1` | `-2866 -5337 -5393` | **保留（移植）** |
| c3 P2-A `RadiusTile4Scan`（+3.6 µs） | `-1648 -1668 -1753 -1909 -1918 -1947` | **撤销**（取 v2030） |
| c4 Plan A `RadiusGlobalCSR` 的 `out0` 16 行/环槽（+14.4 µs） | `-4759 -4808 -4931` + 结构体注释 `-4393 -4400` | **撤销**（取 v2030） |
| host `us_cap = (m<=24) ? 8 : 20` | — | **撤销**（host 逐字节回 v2030，`cap = wide_axis ? block_dim : 20`） |
| `RadiusGridSink` 注释、`RadiusCellExact/Group` 注释、`SetTiling` 注释压缩 | `-1009 -2254 -2602 -4999` | 跳过（纯注释，无代码） |

⇒ **唯一功能变量只有 §2 那一条**；上表左两行是"父包已验证的正向读数"，右四行是"父包负轴的逐字节回退"。
可复核：`python -B build/_v2032_build.py` 幂等重跑，`keep = {2866, 3701, 3796, 3900, 3945, 5337, 5393}`。

## 2. 唯一变量：`RadiusGlobalCSR` 的「格首排池」（`op_kernel/radius.cpp`）

### 2.1 机制
阶段 4 的散点写入是**核主序 + 核内 j 升序**（块起点 `dst = u.cMy[cid] + slot`，块按 `bid` 升序落），
⇒ 每格的 ≤9 个邻域块**各自是一条 j 升序段**。旧代码在每条查询里对 `GatherMask` 压出来的命中做
**逐命中标量插入排序**（c4 实测口径 152.6 µs = 34.5%）。本包做两件事：

1. **每格排一次池**（`RadiusSortPool`，L4368）：把 3×3 邻域池 `[0,256)` 按 `j` 升序原地重排，
   三个平面（`ppx/ppy/ppj`）用同一置换。代价按格摊到 `qpc ≈ 25.15` 条查询上。
   硬件路径 = 8 个 32 块 `Sort32`（**降序**）→ 2 次 4 路 `MrgSort` → 1 次 2 路 `MrgSort`（`validBit=3`），
   全部定长 256 lane，见 `RadiusSort256`（L4317）。
   排序键取 **`-j`**（`Sort32` 降序 ⇒ 取负号即 `j` 升序）；8 对齐填充槽 `j == -1` 用 `-1e30` 罚到池尾。
   **池内 `j` 两两不同 ⇒ 不存在同分**（唯一同分是池尾被罚的填充槽，它们永远不命中）。
2. **删掉逐命中插入排序**：排过池后每条查询的 `GatherMask` 压实结果天然 `j` 升序 ⇒ first-K 就是升序前 K 个，
   `Cast(int32 ← float)` 一次整段搬到 `u.row32`（L4859 分支），再走**原封不动**的 `Cast(int64)` + `DataCopyPad`。

配套三条，都不是新变量、而是让上面这条成立的必需件：
- **`ignore_same_index`**：池已升序，不能"压实后再删一格"（那要挪整段），所以沿用本包**已真机验证**的
  算术惩罚（`[v2012]` 形态，5 条 op：`Adds(-qi)`→`Mul(self)`→`Mins(1)`→`Adds(-1)`→`Muls(-1e30)`→`Add(dd)`）：
  `min(d²,1)-1` 只在 `d==0` 时非零 ⇒ 只在 `j == qi` 那一 lane 把距离打成 `1e30`。L4835。
- **`al = 256`**（L4778 起）：排池分支把比较/压实范围**定长**到 256 lane，填充槽由 `Duplicate(POISON/-1.0f, 256)`
  保证已定义；非排池分支仍是 64 对齐的 `al64`。**两分支的 GM 写回逐槽相同。**
- **`[cnt, nc8)` 的 `-1` 复填**：`GatherMask` 按 32 B 粒度写，`hits` 尾部可能是残渣 ⇒ 逐槽复填 `-1`（≤ 7 次标量写）。

### 2.2 红线自查（逐条对照 AGENTS §4）
| 红线 | 本包做法 |
|---|---|
| `Sort32` 第三参是 `LocalTensor<uint32_t>` 原始下标 | `sramp.ReinterpretCast<uint32_t>()`（`sramp = u.cMy`，一次性小表 `sramp[i] = i`） |
| `Sort32` 输出 8 B/对 `[float score, uint32_t idx]` | payload 在 8 B 对里的字节偏移由**自检**给出（`pbase ∈ {0,4}`），不写死 |
| `MrgSort` 两缓冲不重叠、dst/src 独立 | `spA[180736,184832)` 与 `spB[182784,184832)` 不重叠；级间 `PipeBarrier<PIPE_V>` |
| `elementLengths ≤ 4095`、`validBit ∈ {3,7,15}`、`repeatTimes = 1` | 32×4 / 128+128 / `validBit = 15`、`3`；`repeatTimes = 1` |
| **禁用 `unsigned↔浮点` 强转** | 本包无 `(float)(<unsigned>)`；`pbase` 只做 `uint32_t` |
| `Duplicate<int64_t>` 不可用 | 沿用 `Duplicate(int32) + Cast(int64) + DataCopyPad` |
| UB ≤ 192 512 B | 新工作区 `[180736, 184832)`（`static_assert` 守），峰值 184 832 ≤ 192 512 |
| 禁 `PRINTF`/`getenv`、`workspace = 0` | 未引入 |

### 2.3 fail-closed 自检（**这是本包唯一"赌硬件语义"的地方**）
`RadiusSortCalib`（L4398）用**与生产逐字相同**的 256-lane 路径跑已知序列（score `= +i`、payload `= i+7`），
期望 payload 序列恰为 `262, 261, …, 7`：**逐槽 256 次核对** + 从首两槽反解 `pbase`。
- 通过 ⇒ 记下 `pbase`，放行**本核后续所有格**；
- 任一槽不符 ⇒ 返回 false，本核此后一律走插入排序老路。
- 自检是**每核一次**（`spTab`），且**逐格独立**：资格 `spOK` 在格内计算、**不 `return false`**、
  不产生任何跨核依赖、不改 GM 写序 ⇒ 即使 40 核结论偶发不一致也不会写坏半格。

### 2.4 分派门（每格局部）
`bool spOK = (DD == 2) && (qn >= 4) && (real >= 64) && (used <= 256);`（L4778）—— 判题 c4 的
池 ≈ 216 lane、`qpc ≈ 25` ⇒ 命中；`real < 64`（小格）、`used > 256`（超挤格）、D=3（c5，27 邻域）⇒ 逐格回落老路。
**回落路径逐字节 = v2030/v2031 原样**（`else` 分支一行未动）。

## 3. 为什么不是已闭方向
- 闭环表里"整行向量写"关的是 `v838`（D1+D2：预填 `-1` + 常量长度写 + 逐命中 `(i,id)` 对**跨行重排**，c4 `+8.4 µs`）。
  本包**不动行内布局**：写回仍是"int32 行 + `Cast(int64)` + 1 次 `DataCopyPad`"，只删掉**填行之前**的标量排序。
- "写端攒批 / 空槽预填 / 命中先攒 UB 再分段落盘"（`v372/v604/v606/v649/v650`）关的是**搬运动作**，与本包的**顺序整理**不是同一件事。
- `Sort32`/`MrgSort` 在本仓**不是零先例**：`v1932-c6-sort32` 用同一族 API 真机 8/8 Pass（含 `pbase` 标定 + 失败自检），
  本包的校验/标定代码逐字来自那一版（`build/v1932_sort32/shim_sort32.h` 的排序族桩亦然）。

## 4. 预期增益与预登记判据
- 机制账：c4 的插入排序 152.6 µs（34.5%）⇒ 期望回收 ≥ 一半；新增 = 每格 1 次排池（16 条向量/排序 op）
  ÷ 25 条查询 + 每查询 8 条 256-lane op + `Cast`。
- **预登记判据（发炮后逐格比 µs，不比分数）**：
  1. **兑现**：c4（判题 2D 稀疏格）≤ 400 µs（v2031 同窗读数 442.4 µs 口径下 ≥ 一半收益）；
  2. **反证**：c4 ≥ 430 µs ⇒ 机制不兑现，直接回滚；
  3. **不许退化**：c5/c6 ≥ 基线 −1%（本包对 D=3 与小格**零改动**，只付代码体积税）；
  4. c1/c2/c7/c8 只许在噪声内（±0.2 µs）—— 若超 ⇒ 是体积税，按 `[v1031]` 口径记净删除。
- 风险：`localhost` 无法证 32 B 写粒度 / 无符号转浮点禁令 / 真 `Sort32` 语义 ⇒ 见 §6 边界。

## 5. 门禁结果（全部本机可跑的三道，2026-11-29 22:2x）
| 门 | 结果 |
|---|---|
| 体积 / CRLF / 4 文件 | 382 866 B ≤ 383 KB；`\r\n` = 0；`workspace = 0` |
| `python -B build/_prefire_check.py ops/radius/v2032-csr-sortpool --parent=ops/radius/v2031-big-leap` | **PASS（可发）**，0 err / 8 warn（8 条全是 `V_MTE3(0)/MTE3_V(0)` 编号提示 —— 这两组 flag 在 v2030 主体里就是 0 号，与 v2031 的 CSR Plan A 无关） |
| `python -B build/hostwin/host_syntax_check.py v2032-csr-sortpool` | **PASS**（A 默认态；"开关行没找到"= 与父包同一条既有提示，B 态历来跳过） |
| `python -B build/v2032_csr_sortpool/test_csr40.py` | **20/20 PASS**：40 线程真同步 A/B **逐字节相同**、`nqsum == m`、`unwritten 0/0`、`viol = 0`、`mrgsort == 3 × sort32` |

### 5.1 40 核同步结果 + **排池分支执行计数**（插桩 = 排序族桩里的 `g_n_sort32/g_n_mrgsort`，`thread_local` 后按核汇总）
```
排池分支执行证据：4/20 个用例里有格子真进排池路
  sortpool-d2-c4scale      sort32=173  mrgsort=519   ← 判题 c4 规模（n=20000/m=2048/D=2/r=0.06）
  c4like-sparse-d2-ign     sort32=107  mrgsort=321
  overfull-cell-hot-d2     sort32= 26  mrgsort= 78
  sortpool-d2-c4scale-ign  sort32=  3  mrgsort=  9
```
其余 16 条（4 条 D=3、2 条退化、超挤格、小格）`sort32 = 0` —— 与 §2.4 的门**预期一致**，且 A/B 仍逐字节相同。
⇒ **不是"新分支等于没写"**：`c4scale` 那 173 次里含 40 次每核自检 + 40×3.3 格排池。

## 6. 证据边界（本地 ≠ 真机）
1. **本地 shim 没有真 `Sort32`/`MrgSort`**（AGENTS「仪器现状」明写）⇒ 排序族桩是按官方语义**新写**的模型
   （`build/v1932_sort32/shim_sort32.h`，本包由 `compose()` 拼进 TU）。它只能证**语义/句法**，
   不能证真机同一 score 的 tie-break、8 B/32 B 对齐行为、`MrgSort` 的 `validBit` 实现。
2. **唯一对冲 = §2.3 的自检**：真机若在布局/语义上与 v1932 不同，自检失败 ⇒ 逐核回落老路（性能归零，但**结果正确**）。
3. 本地 shim 也**不实现** 32 B 向量写粒度、`unsigned↔浮点` 禁令 ⇒ "本地 20/20 全绿"只等于"语义对"。
   逐条红线靠**照抄 v1932 真机已验证形态**（`Sort32(sdst, sf, idxU, repeat)`、`MrgSortSrcList<float>` 四段、
   `MrgSort4Info` 的 `elementLengths/validBit/repeatTimes/ifExhaustedSuspension`、`Gather(..., pbase, ...)`）。

## 7. 复现
```
python -B build/_v2032_build.py                 # 幂等重建 4 文件（含注释瘦身）
python -B build/_v2032_test.py                  # 重建 build/v2032_csr_sortpool/test_csr40.py
python -B build/v2032_csr_sortpool/test_csr40.py
```
注释瘦身（`TRIM_TARGET = 8600`，L 见 `build/_v2032_build.py`）= **只删"独占一行的 `//` 注释"且保留每个注释块首行**：
本内核 `R"(` 原始串 0 个、无 `\` 续行注释、不碰 `/* */` ⇒ 删掉的永远是纯注释行，**代码逐字节不变**
（瘦身前后 40 核 20/20 与全部触发计数完全一致，即为该断言的自检）。
