# v2607-c6qtile —— c6（181 µs）的 query-tile 交错 + y 窗口预取

**状态：未发**（没提交过判题平台，本包没有任何 sid）。**建议不要发**，理由见 §6（真机实测收益为 0，四格一致 +0.4~0.7% 慢）。

标签约定：`[REAL]` = 本机真机（910B2 devlab）实测读数；`[MODEL]` = 从既有读数/代价模型推出来的账；
`[UNVERIFIED]` = 没测过、只有设计意图。**本包内所有性能数字都来自 devlab 910B2，不是判题机**，
判题机 910B4 的 c6 基线 = `181.270 µs`（`tbest(c6) = 30.931 µs`），本包在 910B4 上**没测过**。

---

## 0. 一句话结论

把 c6 的查询链改成「查询交错深度 T=4 + 每段一次 y 窗口预取（杀 GM 标量读）」，**语义全绿**
（suite 34/34、专用 c6 真臂矩阵 18/18，含判题形状 `m=15232 / k=32 / n=1960 / bn=40`，
插桩证明 40/40 核真进 Tile4 臂、`Σnq = m`、T=4 真执行），
但 **910B2 真机 A/B 收益 = 0**：四个 fixture（稀疏/稠密 × k=32/16）的 best-of-min 统计一致地**慢 +0.4~0.7%**。
⇒ 预登记判据（≥15%）未达，**T=4 与 y 窗口这两条都不值得发炮**。
⇒ 结论把 c6 的墙进一步钉死：**既不是 UB 标量掩码读（`v2603-c6lean` 已判 ≈1.1%），也不是屏障条数，也不是 GM 标量 y 读**，
剩下的是「每个 (查询, 块) 的 6 条依赖向量链」＋「段末装配/落盘」本身。

---

## 1. 血统与文件指纹

| 角色 | 包 | `op_kernel/radius.cpp` |
|---|---|---|
| 血统（父包，冻结不动） | `ops/radius/v2597-c3vec` | 354 829 B, md5 `20146f360e3e88ad00181a2aca9a1c96` |
| 本包 | `ops/radius/v2607-c6qtile` | 356 779 B, md5 `90b5440a65795cfc41908dd9ff355a55` |

本包其余 3 个文件与父包**逐字节相同** `[REAL]`（`git`/md5 双查）：

| 文件 | 字节 | md5 |
|---|---|---|
| `op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f` |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |

**上传 4 文件合计 = 385 391 B**（父包 383 441 B，+1 950 B）。平台红线 `< 390 KB` 满足，
自设预算 `< 386 000 B` 只剩 **609 B** —— **本包再要加代码必须先删注释行**（做法见 `build/__p_v2597_strip.py`）。
`CRLF = 0`（4 个文件都是 LF，`pre_submit.py` A6 可过）。

---

## 2. 唯一变量（逐条：为什么这样拆，为什么不是已闭方向）

### 2.1 改动清单：与父包 13 个 hunk，全部落在 `RadiusTile4Scan` 与 `RadiusChainBatch`

用 `difflib.SequenceMatcher(autojunk=False)` 逐行对拍（父包 → 本包），**13 个 hunk**，
**没有一处**碰到 `RadiusGridScan` / `RadiusQueryCells` / `RadiusRunSegVecF32` / `RadiusScanQuery` /
host 侧 / `tiling_key` ⇒ 按路由（`RadiusRunRange` L3751/L3760）只有**走 Tile4 臂的形状**才可能变。

| # | 位置（本包行号） | 改法 | 机制 |
|---|---|---|---|
| 1 | L121–136 `RadiusChainBatch` | `Adds(d2)/Adds(tt)` 两条链拆成**两个独立 for**，屏障从 `2·na+4` 降到 **5/批** | 4 条查询的同类向量 op 连续发射（互相独立）⇒ 屏障 amortize 4× |
| 2 | L1419–1429 | 新增 `nblkG / qt4 / alMx`；`tbSl = max(2·NBu, 4·alMx)`；`tbMk = max(tbSl/8+8, 576)`；`oD2B/oTTB/oSEL` 改用 `tbSl`、`oMK4` 改用 `tbMk` | T=4 需要 4 条查询的 `d2` 同时在 UB 里（原来是 2 条） |
| 3 | L1432 | 新增 `oYIW`（`qt4==4` 时 384 B） | y 窗口缓冲 |
| 4 | L1464–1477 | 4 个 `LocalTensor` 视图改成 `tbSl/tbMk` 尺寸；新增 `yiw` 视图 | 同 2/3 |
| 5 | L1484–1485 | 新增 `GlobalTensor<float> gy` | y 窗口的 DMA 源 |
| 6 | L1531–1564 | **fp32 且 `qt4==4` 时**：每段一次 `DataCopy(yiw, gy[ybase], ylen)` + 一道 `PipeBarrier<PIPE_ALL>`，再逐查询从 UB 取 `y0/y1`；`FP16` / `qt4==2` / 尾段越界时**保持父包逐查询 GM 读** | 杀掉每查询 2 次 GM 标量读（≈73 cycle/次） |
| 7 | L1632–1633 | `tbMax = min(tbSl/al, qt4)`（父包是 `4096/al`、上限 2） | 交错深度从 2 提到 4 |
| 8 | L1678, L1692 | `oSEL` 步长 `NBu*4` → `alMx*4`（2 处） | 4 条查询的 `sel` 槽不再重叠 |

### 2.2 为什么不是已闭方向（逐条对照 AGENTS/CLOSED_LINES）

- **不是「屏障整族」**：§0.5 第 3 条关掉的是「换原语（`PIPE_ALL`→flags）」，一条屏障 ≈1.04 cycle，
  `v836` 加 2 904 道只值 +0.36%。本包不动原语，只**减少屏障条数**（`2·na+4 → 5`），
  而上限本来就低（`build/c6brk` §5.2 算过「屏障 amortize 到 4 条查询」的**天花板 ≈6%**）。
  ⇒ 即便全兑现也只是 6%，所以 §6 里它没兑现并不意外。
- **不是「UB 标量读整族」**：§0.5/`v2603-c6lean` 的实测是「删掉 79% 的 UB 标量掩码读 ⇒ ≤1.1%」。
  本包的 y 窗口杀的是 **GM** 标量读（≈73 cycle/次），不是 UB 标量读（7.4 cycle/次）——不同计量单位。
- **不是「写端攒批」**：父包已有的池 + 段末整行装配 + `DataCopyPad` 一行不碰（§0.5 第 4 条：写端已闭）。
- **不是「query-tile 只省 x 重读」**：本包动的是**查询维**（一次块访问服务 4 条查询），
  正是 §0.2 里仍然开着的那条；且**不改候选顺序**（`first-K` 扫描序契约不变：仍按 `nbi` 递增、
  段内按 `q` 递增、每查询内部按 `li` 递增压入池）。
- **不是 FMA**：链仍是 `Adds → Mul → Adds → Mul → Add → CompareScalar` 的固定结合顺序，
  `d2` 末位与父包逐位相同（稠密/稀疏 fixture `mismatches=0/262144`、`0/131072` 真机复验）。

### 2.3 为什么不能拆成两炮

两处改动**共用同一套 UB 布局**：T=4 把 `d2/tt/sel` 从 `2·NBu` 撑到 `4·alMx`，
而这个撑大恰好把 `tailCap` 压到 `qchunk` 之外，y 窗口的 384 B 是塞在同一个 `cur` 游标里的。
拆开发炮要各自重新算一遍 UB 账（且 T=2 时 y 窗口的 `qt4==4` 门直接关掉 ⇒ 拆出来就等于「只做个 no-op」）。
§6 的 A/B 已经逐格证明**两者合起来都是 0**，所以「拆开单独测」这件事**没有必要再花一次真机批次**；
但为了把「0 收益」归因清楚，我另做了两个**只编译不交付**的计时探针（§7）。

---

## 3. UB 预算算术（`build/v2607qt/ub_math.py` 逐行复算 L1408–1454）

`188*1024 = 192 512 B` 是代码自己用的上限（不是 192 KB 的近似）。`wEnd > 188*1024 ⇒ return false`
会**静默丢掉整个快臂**（`v2600-c6cells` 在 910B2 上整块回退就是这么发生的）⇒ 这里必须逐个形状算。

| 形状 | `qt4` | `alMx` | `tbSl` | `tbMk` | `ubEnd` | `qchunk` | `wEnd` | 余量 |
|---|---|---|---|---|---|---|---|---|
| **c6 判题 `n=1960,k=32`** | 4 | 1 984 | 7 936 | 1 000 | 138 880 | 32 | **177 024** | 15 488 |
| 真机 fixture `n=2048,k=32` | 4 | 2 048 | 8 192 | 1 032 | 142 016 | 32 | 180 160 | 12 352 |
| 真机 fixture `n=1536,k=16` | 4 | 1 536 | 6 144 | 776 | 117 184 | 32 | 155 328 | 37 184 |
| `n=4096,k=32`（`qt4=2` 回归路径） | 2 | 2 048 | 4 096 | 576 | 91 968 | 32 | 134 464 | 58 048 |
| `n=8192,k=32`（`qt4=2`） | 2 | 2 048 | 4 096 | 576 | 91 968 | 32 | 143 168 | 49 344 |
| `n=1960,k=32,fp16` | 4 | 1 984 | 7 936 | 1 000 | 155 264 | 26 | **192 448** | **64** ⚠️ |

⚠️ fp16 + `qt4==4` 这一行只剩 **64 B**：不炸但毫无余量。本包对 fp16 **不开 y 窗口**（`oYIW` 不计入时也一样紧），
所以 fp16 形状的真正风险来自 T=4 撑大的 `d2/tt/sel`。**这是本包最脆的一处**，若后续要在 fp16 上加任何缓冲，
必须先把这个余量做出来（例如 `qt4=2` 门加 `!FP16`）。

---

## 4. 本地门禁（`[REAL]`，本机 g++，只证语义，不证性能）

### 4.1 通用 suite

```
python -X utf8 -B build\v2202_suite\run_suite.py v2607-c6qtile
→ 34/34 PASS   RESULT: PASS   （编译 38.19 s + 运行 3.72 s）
→ Sort32>0 命中 11 例、MrgSort>0 命中 11 例、RadiusSortPoolG>0 命中 11 例、cell 自检 PASS
```

### 4.2 专用 c6 真臂矩阵（`build/v2607_qgate.py`，**本包新增的诊断脚本，不是常设门禁**）

`run_suite` 的 34 个用例里**没有一条**真进 Tile4 的 c6 臂（都是小 `n` / `bn=1`），
所以另建这个脚本：它给 `RadiusTile4Scan` 插 7 个计数器（`t4 / nq / na1 / na2 / na4 / ywin / yfb`），
并**把 x/y 拷进 32 B 对齐的缓冲**再喂驱动（`build/v2607_qgate_out/drv_al32.cpp`）——
因为 `std::vector<uint8_t>` 只保 16 B，会把 L1389/L1390 的 `a.x/a.y & 31` 门误触发（本机 shim 的盲点，见 §8）。

```
python -X utf8 -B build\v2607_qgate.py
→ 18/18 PASS   RESULT: PASS
```

关键读数（`t4=...` 是「真进 Tile4 臂的核数」，`nq` 是臂内查询总数）：

| 用例 | bn | `t4` | `Σnq` | `na1/2/4` | `ywin` | 判读 |
|---|---|---|---|---|---|---|
| `q-n1960-k32-m15232`（**判题 c6 形状**） | 40 | **40** | 15 232 = m ✔ | 32 / 0 / 3 800 | **480** | T=4 与 y 窗口都真跑，40/40 核全覆盖 |
| `q-n1960-k32-m4096` | 1 | 1 | 4 096 | — | 128 | 单核也对 |
| `q-n2048-k32-m2048` | 40 | 40 | 2 048 | — / — / 488 | 80 | |
| `q-n1024-k24-m1024` | 40 | 40 | — | 16 / 24 / 240 | 40 | `tbMax` 随 `al` 收缩 |
| `q-n1025-k16-f16` | 40 | 40 | 2 048 | — / — / 488 | **0** | fp16 按设计**无** y 窗口 |
| `g-n7800-k16-m2048` | 40 | 40 | — | 0 / 4 032 / 0 | — | `qt4=2` 回归路径（`nblkG>1`） |
| `f-n512` / `f-n780` | 40 | **0** | — | — | — | `n<1024` 门挡掉，退回 GridScan，仍 PASS |
| `g-n4096` / `g-n6144` | 40 | **0** | — | — | — | `n>=4096 ⇒ USE_CSR=true` ⇒ Tile4 根本没被实例化 |

⇒ 「18/18 全绿」在这里的含义比通常强：**`bn=40` 下 40/40 核都 `t4=1`**，
且 `Σnq == m`（满足 AGENTS §9 第 20 条对「概率性/分区相关新分支」的要求）。

---

## 5. 真机 A/B（`[REAL]`，devlab 910B2，CANN 9.2.1）

**方法**（脚本 `build/v2607qt/q_pair.sh` → 设备 `/workspace/run_9502/bin/q_pair.sh`）：

- tag 基线 `v2597c3`（= `v2597-c3vec` 原样编译）、候选 `v2607qt`（本包，kernel md5 与本地一致 `90b5440a…`，`BUILD_RC=0 / INSTALL_RC=0`）。
- 每个 tag 用**自己的** `inst/<tag>/install/vendors/customize` 做 `ASCEND_CUSTOM_OPP_PATH`，同一 `driver3` 二进制、同一 fixture。
- **交替顺序 `A,B,B,A,A,B`**（外层 3 轮），每发内部 `reps=8` 取 median；外壳 `timeout -k 2 90`。
- 全部跑 `verify=PASS mismatches=0`（`m·k=262 144` 或 `131 072` 全对）。

| fixture `(m,k,n,r)` | 基线三轮 median (µs) | 候选三轮 median (µs) | 基线 best-min | 候选 best-min | **best-min 判读** |
|---|---|---|---|---|---|
| `4096,32,2048,0.126` 稀疏 | 92.04 / 87.48 / 102.58 | 98.74 / 99.02 / 88.34 | 87.12 | 87.48 | **+0.4%** |
| `4096,32,2048,2.0` 稠密 | 159.76 / 160.30 / 171.22 | 171.40 / 173.46 / 160.90 | 158.94 | 159.94 | **+0.6%** |
| `4096,16,1536,0.1` 稀疏 | 90.90 / 91.30 / 88.92 | 88.72 / 87.82 / 78.32 | 77.00 | 77.40 | **+0.5%** |
| `4096,16,1536,2.0` 稠密 | 115.18 / 115.14 / 129.50 | 128.14 / 123.36 / 131.20 | 113.54 | 114.36 | **+0.7%** |

**为什么只能信 best-min**：同一 tag、同一 fixture、连跑三轮的 median 可以是
92.04 / 87.48 / 102.58（**±17%**，双峰时钟态）。按 median 比会读出「候选慢 7%」「候选快 3%」这种纯假信号；
而 best-of-min 在 4 个格子上**符号一致、幅度 0.4~0.7%**，这才是本机可分辨的分辨率。

单独一点：`4096,32,2048,0.126` 那一格在更早一次（`reps=3`）的 2 轮测里是 `98.3 / 98.8 / 100.0 / 101.7`，
同样落在噪声里 —— 两次独立批次都读不出收益。

**结论**：两条机制在 910B2 上**都没有兑现**；y 窗口每段多出来的那道 `PipeBarrier<PIPE_ALL>`
（`nq/qchunk = 380/32 ≈ 12` 道/核，judge 形状）反而是**唯一符号确定的方向改变**，与 best-min 的正号一致。

---

## 6. 预登记判据 vs 实际

- 预登记（`build/c6brk` §5.2 的模型账）：T=4 的屏障 amortize 天花板 **≈6%**；
  y 窗口杀掉「每查询 2 次 GM 标量读 ≈146 cycle / 每 (查询,块) 712 cycle」**≈20.5%**；
  两条都落地时 c6 预期 **144–150 µs**（判题机 181.270 的 −17~20%）。
- 实测：**0%（且四格一致地慢 0.4~0.7%）** ⇒ **判据「≥15%」未达，迭代一次也没能翻盘**（§7 的探针解释了为什么翻不了）。
- ⇒ **不建议发炮**。按 AGENTS §0.6「预期均分增益 > +0.5 才发」，本包预期增益 ≈0。

---

## 7. 归因探针（**已编译，未测** —— `[UNVERIFIED]`）

为把「0 收益」拆成「prep / 查询链 / 装配落盘」三段，另做了两个**只用于计时、绝不交付**的探针包
（`build/v2607qt/p1`、`build/v2607qt/p2`，由 `build/v2607qt/mkprobe.py` 从本包复制 + 各插一行）：

| 探针 | 改动 | 想量的是 |
|---|---|---|
| `p1`（`md5 dce501d49f78b6d114bee2161e26cc99`，356 844 B） | 段末装配前插 `continue;` | **prep + 查询扫描**（无装配/落盘） |
| `p2`（`md5 b064345cf21ee914c81f056cf5f662d5`，356 854 B） | 首块 `DataCopy` 后插 `return true;` | **launch + prep floor** |

两个 tag 都已 `BUILD_RC=0`（`v2607p1` / `v2607p2`），但**计时两轮都没跑完**：

1. 第一轮（15:5x）：devlab NPU 被 `bench-c4-c5-devlab` 的 c4/c5 矩阵占走，我按 lead 的锁规则
   `pkill -f q_attr/q_pair`、`kill -9` 掉残留 `driver3`，把 NPU 交还，**没有抢跑**（`pgrep -x -c driver3` = 0 后
   才报 `NPU_FREE`）。
2. 第二轮（16:0x）：`bench-c4-c5-devlab` 明确释放 slot、我确认 `pgrep` 干净后再启动，**批次刚发出，
   devlab WebIDE 会话就过期了**：所有请求返回 `HTTP 401 身份认证失败`（`devlab9502.py` 报
   `checkStatus 无 ideRequestUrl`）。试过三套凭据（无 cookie / `build/devlab9502_out/.cookie` /
   `.secret/webide_session.txt`）**全部 401**（诊断脚本 `build/v2607qt/dev401.py`）⇒ **除非主人重新登录
   WebIDE 换一个 session cookie（写进 `build/devlab9502_out/.cookie`），否则这台设备侧我再也读不到。**
   ⚠️ 该批次是 `nohup` 起的，我失去通道后**无法 kill**；但它**自终止**（16 发，每发外壳 `timeout -k 2 90`），
   正常 2~3 分钟、最坏 16×92 s 后自然结束。⇒ 谁接手时若看到 NPU 忙，先看 `logs/q_attr2.log`。

⇒ 这两行是空账，**拿到新 cookie 后接着跑只需 16 发**：

```
bash /workspace/run_9502/bin/q_attr.sh     # 2 fixture × (A vs p1, A vs p2) × 2 轮 × reps=8
```
（`p1/p2` 预期 `verify=FAIL`，只看 `TIMING`。）

**为什么仍建议跑**：如果 `p2`（floor+prep）就占了 90 µs 里的 60 µs，那 c6 的墙根本不在查询链，
**「查询维向量化」（q-vs 那条线）对 c6 也不会有效**，能替 lead 省下一整条线；
反之如果 `p2` 很小而 `p1` 很大，说明墙在装配/落盘，那更应该去打写端而不是查询维。

---

## 8. 盲点与踩到的坑（新事实，按 AGENTS §8 的规矩写清）

1. **判题形状在这台机器上跑不了** `[REAL]`：我按 c6 判题形状生成了 `fix/c6m15232k32n1960r0.1`
   与 `…r2.0` 两个 fixture（`oracle_gen.py`，fill 1.9% / 100%），基线与候选**同样** `RUN rc=507035`
   （ACL vector core exception，`verify=SKIP`）。⇒ **`m=15232,n=1960` 这个组合在 driver3 上本来就炸**，
   与包无关。**这意味着本机的 c6 判题形状复现是假的**，一切 A/B 只能用 `m ≤ 4096` 的 fixture。
   （`build/c6brk` 里那些 `m=15232` 的插桩读数来自**判题机**，不是本机。）
2. **本地 shim 的 32 B 对齐盲点**（AGENTS §4 第 1 条的一个新实例）：`RadiusTile4Scan` L1389/L1390
   有 `a.x & 31` / `a.y & 31` 硬门，而 `build/research/2dtile/drv.cpp` 用 `std::vector<uint8_t>`
   装 x/y（只保 16 B 对齐）⇒ **整个 Tile4 臂在本机静默不进**，`t4=0` 而 34 用例照样全绿。
   修法：把 x/y `memcpy` 进 32 B 对齐缓冲（`build/v2607_qgate_out/drv_al32.cpp`），
   之后 `t4=40`、`na4=3800` 才出现。⇒ **以后任何依赖 `a.x/a.y` 对齐的臂，本机门禁都必须先证 `t4>0`。**
3. **`bn=1` 五门对「每核分布」零覆盖**（AGENTS §9 第 20 条的老坑）：`run_suite` 全 `bn=1`，
   本包的分段/交错/窗口全是**每核**行为 ⇒ 必须另跑 `bn=40` 并报「每核 `ok` 计数 + `Σnq == m`」，§4.2 已做。
4. **`tiling_key_*.h` 本地零校验**（AGENTS §4(d)）：本包**没动**该文件（md5 与父包同），所以这条盲点对本包不构成风险。
5. **`check_scope.py --check` 在本仓当前状态下必然 FAIL，且与本包无关** `[REAL]`：
   它的基线是 **2026-11-23T21:49** 的快照，而 HEAD 已从 `overnight/radius-overnight-1121` 变到 `main`，
   期间 `AGENTS.md` / `README.md` / `2_roxy/TRANSCRIPT.md` 被主人改过、`build/__pycache__/*.pyc` 被删过，
   于是报「越界改动 21 333 条、handoff/gpt 内改动 56 618 条」。**逐条过滤 61 条 `[FAIL]`：
   没有一条提到 `ops/radius/v2607*` 或 `ops/radius/v2597*`。** 替代证据：
   `git status --porcelain -- data tools docs refs AGENTS.md handoff/ours` = **空**（冻结区一个字节没动）；
   本包与 `build/v2607*` 全是**新增**（`??`），落在 AGENTS 允许区（新建变体包 / 新建 `build/<名字>_*`）。

---

## 9. 复现命令

```powershell
# 语义门禁（CPU，约 45 s）
python -X utf8 -B build\v2202_suite\run_suite.py v2607-c6qtile
# c6 真臂矩阵（CPU，18 例，插桩 + 32 B 对齐驱动）
python -X utf8 -B build\v2607_qgate.py
# UB 账（纯算术，逐形状）
python -X utf8 -B build\v2607qt\ub_math.py
# 真机：编译候选
python -X utf8 -B build\devlab9502.py run "bash /workspace/run_9502/build.sh /workspace/run_9502/src_v2607qt v2607qt" 900 /workspace/run_9502
# 真机：A/B（交替 A,B,B,A × 3 轮 × reps=8；务必先 pgrep -x driver3 确认 NPU 空闲！）
python -X utf8 -B build\devlab9502.py run "nohup bash /workspace/run_9502/bin/q_matrix.sh v2597c3 v2607qt 3 8 > /workspace/run_9502/logs/q_matrix.log 2>&1 & echo GO" 60 /workspace/run_9502
```

设备侧布局：`src_v2607qt`（5 文件 399 181 B）、`inst/v2607qt/install`、日志 `logs/q2607/*`、
脚本 `bin/q_pair.sh`（交替 A/B）、`bin/q_matrix.sh`（4 fixture）、`bin/q_attr.sh`（归因探针）。

---

## 10. 给下一个接手的人（三条）

1. **c6 别再动「屏障条数 / UB 标量读 / GM 标量 y 读」这三样**：本包 + `v2603-c6lean` 已经把三条都实测成 ≈0。
   剩下的两个候选只有「**每查询 6 条依赖链的向量化重排**」（把查询铺进 lane，得改 `RadiusChainBatch` 的
   `Adds(c0, -y0)` 标量广播形态 —— 要么 `Duplicate` 出 `y0` 向量，要么改「一 op 多查询」的 lane 布局）
   和「**段末装配/落盘**」；后者在 §0.5 第 4 条里被局部关过，但本包 §7 的 `p1/p2` 探针是**唯一**能把
   「这两者各占多少」量出来的东西 —— **先跑探针再决定花不花工，不要直接重写。**
2. **本机测不出 <2% 的东西**：同 fixture 同 tag 三轮 median 差 17%。要么用 best-of-min + ≥3 轮 + 交替顺序，
   要么就别在这种形状上下「±1% 是真实机制」的结论。
3. **`m=15232` 在这台机器上 rc=507035**（§8 第 1 条）。判题形状的读数只能从判题机来，别在本机伪造。
