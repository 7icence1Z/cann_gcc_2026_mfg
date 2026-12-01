# v2026-grand-us4-csr —— 四段正交成果的**合体包**（µs 四格 + ms 四格同时带走）

> **sid：未发**（本次任务明令「不提交平台、不碰 git」⇒ 本包只有本地门禁读数，没有任何判题机读数）。
> 任何「快 / 省多少 µs」的句子在本文件里都带 `[UNVERIFIED]`，并写明**预期值 + 依据 + 反证条件**。

---

## 0. 一句话

把四个**各自已在判题机 8/8 通过**的正交改动装进同一个 4 文件包，**零魔改**：主体是
`v2025-us4-ultra`（内含 `v2022-c2direct` 与 `v2019-c2logn-us4clean`），`RadiusUbDirect` 的**函数体**
逐字节换回 `v2014-c3q40-il8` 的 256.1 µs 那一版，再把 `v2023-csr-turbo` 的 `RadiusGlobalCSR`
整块搬进来并**只对 `SMALL_US == 0` 的 ms 四格实例化**。

四个来源包都是在判题机上 8/8 Pass 过的成品，**本包不新增任何算法**，因此设计风险的唯一形态是
「叠加后互相打架」（§7 逐条给了判别方法）。

---

## 1. 四段血统（全部整目录复制 / 整块搬入，无一处魔改）

| 段 | 来源包 | 来源 `op_kernel/radius.cpp` md5 | 它带来的东西 | 它在来源包里的真机读数 |
|---|---|---|---|---|
| A（底座） | `ops/radius/v2025-us4-ultra` | `7926d88956722c04d7085647d408d3c1`（326 201 B） | c1/c2/c7/c8 的 y GM→UB `DataCopyPad` 提前到 x DMA 之后、背靠背并行（去掉 4 个 flag + 1 个屏障） | 8/8 Pass（`v2025-us4-ultra` 那一炮） |
| A′（A 内含） | `ops/radius/v2022-c2direct` | `de746f444680a8d51fbb892d3f280fea`（322 555 B） | c2 `bx>1` 的 `RadiusSmallDirect` 零 V→S 快路径（在 kernel 入口 `if constexpr (SMALL_US)` 内） | 8/8 Pass |
| A″（A 内含） | `ops/radius/v2019-c2logn-us4clean` | `5cbd35c20aa2f9057be445389ac5b1a0`（310 169 B） | 「clean」基线（删掉 us4 之前的 log-n 残骸） | 8/8 Pass |
| B（c6 回滚） | `ops/radius/v2014-c3q40-il8` | `7fdd8be83339cba9ba21852225b3c455`（`RadiusUbDirect` 函数体本体） | **256.105 µs 的 c6 函数体**（ILP8 那版） | **256.105 µs**（全仓 c6 最快读数） |
| C（CSR 合入） | `ops/radius/v2023-csr-turbo` | `10810f7e9337b121f987d7c9fa37bdd0`（351 543 B） | `RadiusGlobalCSR` 整块（阶段 3 直方图 / 阶段 5 铺池 / 阶段 5-6 整行写回）+ `DevSyncAll` 薄壳 + `Process()` 里的调用点 | **8/8 Pass**（sid `6b0bfdfa85ad43bbe0a521f9`）：**c4 `442.808 µs`**、**c5 `200.501 µs`**（首次把 c5 压到 3.00× 以内） |

### 1.1 为什么 B 是「回滚」而不是「新写」

`v2025-us4-ultra` 的 `RadiusUbDirect` 继承自 `v2016-c6-fasttail`，而 `v2016` 在判题机上实测
**287~290 µs（比 `v2014` 慢约 31 µs）**。`v2016` 相对 `v2014` 只多了两块：`[v2016 · c6-A]`
批级 512 步掩码归档、`[v2016 · c6-B]` 一趟全宽 `GatherMask` 尾巴；实测这两块是**负收益**。
⇒ 本包把函数体整体换回 `v2014` 的版本（**不是**在 `v2016` 上做减法），保证 `v2014` 的读数可移植。

**逐字节证据**：本包 `RadiusUbDirect` 函数体 md5 = `7fdd8be83339cba9ba21852225b3c455`，
与 `v2014-c3q40-il8` 的同名函数**完全一致**（`build/v2026_grand/_extract.py info` 打出）。
签名先做过逐字节比对：两边的参数表都是
`(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1, int64_t a0, int64_t b0, int64_t a1, int64_t b1)`
⇒ 外部依赖（`RadiusCoreArgs` 字段、`RadiusUb` 布局、`RadiusBitsToFloat` 等）同构，可以整块替换。

---

## 2. `RadiusGlobalCSR` 是什么（搬入部分的机制）

`v2020` 的老臂用**纯标量 + 纯屏障**做四件事：读 40 行直方图、把候选点铺进 UB、写 `out1`、
写 `out0`。`v2023` 把这四件事换成**向量 + `DataCopyPad`**，这是它唯一的机制变量：

| 阶段 | 老做法（v2020） | 本块做法（v2023，44 个 `ok=1` 判据不变） |
|---|---|---|
| 3 读直方图 | 每格一次标量 GM 读 | 40 行一次 `DataCopyPad` 进来，`8 行/批` 向量累加 |
| 5 铺候选池 | 每查询 `9/27` 邻格逐格 `DataCopyPad`（36+18 次） | **整段 `[0, al)` 先投毒，池只铺一次**，循环里 4+2 次 DMA |
| 5 写 `out1` | 每命中一次标量 GM 存（`kk` 次/查询） | `Duplicate`(int32) 行缓冲 + 标量插入 + `Cast`(int64←int32) + **1 次** `DataCopyPad` |
| 6 写 `out0` | 每槽标量 GM 存 | `Duplicate`(int32)×2 + `Cast` + 1 次 `DataCopyPad`（32 B 粒度靠 `cntA=(cnt+7)&~7` 补齐） |

**语义等价的三条硬约束（都在代码注释里钉着，删不掉）**：

1. **`o1` 必须 64 B 对齐**，`n <= 2^24`（点号 j 存成 float，`(float)(int32_t)j`）—— 超界就交给通用臂；
2. **`Duplicate` 长度必须是 8 的倍数**（向量写按 32 B 落盘，不按 `calCount` 截断）；
3. **`Cast`(V) → `DataCopyPad`(MTE3) 跨队列**，必须显式 `V_MTE3` / `MTE3_V` 事件对，
   `PipeBarrier<PIPE_V>` 管不到搬运起点。
4. `SyncAll` 仍 **7 道且全部无条件**（40 核判据只读「无人写过的量」⇒ 全进或全退，否则死锁）。

`RadiusGlobalCSR` 的入场门（`CORE` 段内、纯标量）：
`a.seg || a.bn != 40` ⇒ 退；`n < 4096` / `m < 1024` / `m > 131072` / `n > 2^24` / `k < 32` / `k > 2048` /
`k % 8 != 0` / `o0`/`o1` 非 64 B 对齐 ⇒ 退。逐格 `sumPts > pcap` 时**只降级本格**为标量全扫。

---

## 3. 本包相对 `v2025-us4-ultra` 的**全部**改动（行号为最终文件）

`diff` 一共 **13 个区块**，全部落在下面四处（`build/v2026_grand/_verify.py` 的输出可复核）：

| # | 位置（`op_kernel/radius.cpp`） | 改动 | 字节 |
|---|---|---|---|
| 1 | L3726–L4254（`RadiusUbDirect`） | 函数体整体换成 `v2014` 版（md5 `7fdd8be8…`） | 34 582 B → 35 150 B（**+568**） |
| 2 | L4447–L5049（`[CORE-BEGIN]` 段内、`[CORE-END]` 之前） | 插入 `#ifdef RADIUS_HAVE_VEC` 包住的 `RadiusCsrNoSync` / `RadiusCsrUB` / `RadiusGlobalCSR` + 4 行显式实例化锚 | +35 477 |
| 3 | L5053–L5057（`}  // namespace` 之后） | 插入 `struct DevSyncAll { … AscendC::SyncAll(); }` | +214 |
| 4 | L5170–L5188（`KernelRadius<…>::Process()` 里、`if (off == 0 && (kk & 7) == 0) {` 之后） | 插入 CSR 调用点，**整段包在 `if constexpr (!SMALL_US) { … }` 内** | +1 119 |

### 3.1 `SMALL_US` 隔离（本包唯一「新写」的三行结构）

`Process()` 里新增的调用点被包进 `if constexpr (!SMALL_US) { … }`（L5175）。**理由与等价性证明**：

* host 侧 `op_host/radius.cpp` L112 起：`SMALL_US = wide_axis ? 0u : 1u`，
  `cap = wide_axis ? block_dim : 20` ⇒ `SMALL_US == 1`（µs 四格 c1/c2/c7/c8）时 `blockDim <= 20`；
* `RadiusGlobalCSR` 的入场门含 `a.bn != 40 ⇒ return false` ⇒ **`SMALL_US == 1` 下它永远不可能接管**；
* 于是把调用点包进 `if constexpr (!SMALL_US)` **语义恒等**，却让 µs 四格的 `Process()` 不再实例化
  `RadiusGlobalCSR<…, DevSyncAll>` —— 避免给「体积本来就紧」的 µs 二进制加一份 40 KB 级代码税
  （AGENTS §0.5 第 2 条：+182 680 B 死码 = 0.005 µs/KB，但那是**死码**口径；这里是可执行模板体，
  不去实例化是纯粹的净删除）。

⚠️ **本地门禁对这一行零校验力**：`if constexpr` 的两条分支都要求语义正确，而四道 hostsim 门禁
里只有 `bn=40` 的两道（§5 门禁 5/6）会走**非** `SMALL_US` 分支；µs 分支的等价性靠上面这条
「`bn != 40` 恒退」的算术证明，**不是**靠跑出来的。

### 3.2 与 `v2022-c2direct` 的调用点不冲突（逐点核对）

* `v2022` 的臂在 kernel **入口函数**（`RadiusKer…` / `radius<DT_X, SMALL_US>`）里，由
  `if constexpr (SMALL_US)` 包着（v2026 L4283 / L4292 两处），走 `fastOK` / `segB`；
* 本包的 CSR 调用点在 `KernelRadius<…>::Process()` 里，**是另一个函数**；
* c2 的 `a.seg == true` ⇒ CSR 入场门第一项就 `return false` ⇒ **CSR 永不遮蔽 c2 的 `v2022` 臂**。
  门禁 7（§5）在 `bn=20`、14 个 `bx>1` 用例上逐核验证了这一点（`0:1/1/10 1:1/1/10 …`，20/20 核 `ok=1 ∧ seg=1`）。

---

## 4. 体积账（4 个上传文件，硬红线 **< 390 000 B**）

| 文件 | 字节 | md5 | CRLF |
|---|---|---|---|
| `op_kernel/radius.cpp` | **363 580** | `9f14512fdf2fb8532e2efe2b8fbaa03d` | 0 |
| `op_host/radius.cpp` | 13 440 | `c281f275527b9b83538cd82513bfc720` | 0 |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 0 |
| `op_kernel/tiling_key_radius.h` | 1 146 | `c34c69a6ddb6e9922249c51e8a2a1e88` | 0 |
| **合计** | **379 728** | — | 0 |

* `op_host/radius.cpp` md5 与本仓**每一个**包都相同（`currentWorkspace[0] = 0` ⇒ **`workspace_bytes = 0`**，
  AGENTS §3 ② 的红线）；三个非 kernel 文件是**逐字节复制**，不是重写。
* **合入前**：`v2025` 四文件 = 326 201 + 13 440 + 1 562 + 1 146 = **342 349 B**。
  **合入后**：342 349 + 568（c6 函数体）+ 35 477（CSR 块）+ 214（`DevSyncAll`）+ 1 119（调用点）= **379 727 B**（实测 379 728，差 1 B 是文件末尾换行）。
* **裁剪纪律（唯一被允许的「改动」）**：CSR 块原始 40 244 B，为了让总量落在 **< 380 000 B**
  以内，只删/压缩了**注释行与空行**共 4 767 B → 35 477 B。规则写在 `build/v2026_grand/_trim{,2,3,4}.py` 里，
  每一段替换都断言「被删的每一行 `strip()` 后是空串或以 `//` 开头」，**代码行零改动**。
  删掉的是「机制叙述」（已全文搬进本文件 §2），**保留**了全部危险/不变式注释：
  32 B 落盘粒度、`V_MTE3`/`MTE3_V` 事件对、`Duplicate<int64_t>` 不可用、屏障死锁契约、
  `o1` 64 B 对齐、池容量门、超挤格逐格兜底、显式实例化锚的理由。
* ⚠️ 裁剪过程中发现过**一个真 bug**：`build/v2026_grand/blk/csr_block.txt` 的抽取脚本**漏掉了块末尾的
  `#endif  // RADIUS_HAVE_VEC`**，导致第一版合入包在本地编译时报
  `error: unterminated #ifdef`。已在块文件末尾补回，并在 `_build.py` 里加了
  `assert csr.endswith('#endif  // RADIUS_HAVE_VEC\n')` 与 `#ifdef/#endif` 计数相等的断言。
  ⇒ **这道 `_suite_vec` 编译门是这次唯一抓到它的东西**（`_prefire_check` 的 A1–A4 只看对齐与 DMA 长度，看不出预处理器失衡）。

---

## 5. 七道本地门禁（全部在**最终文件**上跑的，命令与读数逐字如下）

| # | 门禁 | 结果 |
|---|---|---|
| 1 | `python -X utf8 -B build\_prefire_check.py ops/radius/v2026-grand-us4-csr` | **PASS（0 err / 0 warn）** |
| 2 | `python -X utf8 -B build\_suite_vec.py v2026-grand-us4-csr` | **PASS 29/29**（A 列标量链 vs B 列向量臂，逐字节相同） |
| 3 | `python -X utf8 -B build\_suite_cells.py v2026-grand-us4-csr` | **PASS 8/8** |
| 4 | `python -X utf8 -B build\_suite_seg.py v2026-grand-us4-csr` | **PASS 13/13** |
| 5 | `python -X utf8 -B build\v1032_pc.py v2026-grand-us4-csr 40` | **PASS 8/8**（`bn=40` 判题拓扑，cells 臂） |
| 6 | `python -X utf8 -B build\v2026_grand\test_csr40.py` | **PASS 18/18**（40 线程真同步；16 例 `ok=40/40`、2 例退化 `ok=0/40` 一致回退；`Σnq == m`；`unwritten=0`） |
| 7 | `python -X utf8 -B build\v2026_grand\test_c2_bx.py` | **PASS 14/14**（`bn=20`；10 个 fire 用例 20/20 核 `ok=1 ∧ seg=1` 且 `diffM>0`；4 个 nofire 全部静默；`diffB=diffP=PB=0`） |

门禁 6/7 是**按 AGENTS §9 ㉑ 的要求另建的**（五道常设门禁全跑 `bn=1`，对「每核工作量 / `cap` /
`bn==40`」这类分支零覆盖）：脚本从 `build/v2023_csr/test_csr40.py` 与 `build/v2025_c2bx/test_c2_bx.py`
**复制**到 `build/v2026_grand/` 后只改了 `PKG`（门禁 7 另把 `PARENT` 从 `v2022-c2direct` 改成 `v2025-us4-ultra`）。
两处**必要**的本地适配（都只影响本地替身，真机不编）：

* 门禁 7 的 TU 里补了 `namespace AscendC { inline void SyncAll() {} }`
  —— `shim2dt.h` 没有 `SyncAll`，而本包新增的 `DevSyncAll` 薄壳要调它。
  **恒不被执行**：该门禁固定 `bn=20` 且 c2 恒 `a.seg == true` ⇒ CSR 在**任何屏障之前**就 `return false`。
  屏障语义由门禁 6 的 40 线程真同步负责，不是这里。
* 门禁 7 需要 `drvE.cpp`（`v2025_c2bx/` 里的同目录驱动），已**复制**到 `build/v2026_grand/drvE.cpp`。

**门禁 1 的差分模式**（`--parent=ops/radius/v2025-us4-ultra`，本题不要求，但顺手跑了）：
`RESULT: PASS（可发）`，0 err；只有一类 `B2` 提示 —— 新增的 flag 编号 `V_MTE3(0)` / `MTE3_V(0)`
在父包里没有。**这是搬入块的原文**（`v2023-csr-turbo` 用同一套编号在判题机上 8/8 Pass），
且 `RadiusGlobalCSR` 是**独立函数、先于主路径返回** ⇒ 与 `v2025` 主路径的 flag 不存在交叠执行。

---

## 6. 预登记：预期增益 + 反证条件（**全部 `[UNVERIFIED]`**）

| 格 | 预期 | 依据 | 反证条件（命中即判「叠加失败」，回滚该段） |
|---|---|---|---|
| **c6** | `287~290 µs → 256 µs 量级`（−31 µs，−11%） | `v2014-c3q40-il8` 在判题机上的实测 256.105 µs；本包函数体与它 md5 相同 | c6 `> 275 µs` ⇒ 换回 `v2016` 的体没兑现（说明 256 那个读数里有别的成分） |
| **c4** | `→ 442 µs` 量级 | `v2023-csr-turbo` 判题机实测 442.808 µs（8/8 Pass） | c4 `> 470 µs` ⇒ CSR 与 us4 主体互斥 |
| **c5** | `→ 200 µs` 量级 | 同上：`v2023` 判题机实测 200.501 µs | c5 `> 215 µs` ⇒ 同上 |
| **c1/c2/c7/c8** | **不动**（与 `v2025` 逐格同） | 本包在这四格上与 `v2025` 的差别只有「多了不实例化的模板声明」+ 注释；`v2022` 臂与 us4 主体逐字节未变 | 任一 µs 格 `> +2%` ⇒ 体积/布局税真的存在，需删 CSR 块 |
| **c3** | **不动**（`v2023` 的读数说明 c3 会被 CSR 接管且 8/8 Pass） | `v2023` 自己 8/8 过，c3 在它里面就走 CSR | c3 变慢且 `ok` 计数正常 ⇒ 需给 c3 加 `a.seg` 之外的门 |

**发炮判据（沿用 AGENTS §0.6）**：预期均分增益 `> +0.5` 才发。粗算（**必须当场用
`build\_read_shot.py` 打出的同一时刻 `tbest` 复算，本文件的均分一律不算数**）：
c6 `−31 µs` 在 `tbest ≈ 32.4` 量级下约 `+0.10 均分`；c4/c5 若兑现 `−100 µs / −70 µs` 量级，
是本次唯一可能 `> +0.5` 的来源。**八格等权，四格不动 ⇒ 增益只看 c4/c5/c6 三格。**

---

## 7. 风险与未决（按「怎么判别」写，不按「怎么猜」写）

| # | 风险 | 判别方法 |
|---|---|---|
| R1 | **`RadiusUbDirect` 的 256 µs 读数可能依赖 `v2014` 的其它部分**（例如 `RadiusUb` 的字段序、`NB` 的取值）。本包只换了函数体，`RadiusUb` 布局来自 `v2025`。 | 门禁 2/3/5 已证语义；**性能只有真机能判**。判据见 §6 c6 行。 |
| R2 | **CSR 块与 `v2025` 的 UB 布局是否真的不重叠**：`RadiusCsrUB` 的 `TPosition::VECCALC` 固定偏移最高到 180 736 B，`v2025` 主体自己也在用 VECCALC。 | CSR 在**自己 `return true` 之前**不碰主路径的 UB 视图，且 `v2023` 原样如此（8/8 Pass）。块内三条 `static_assert` 已随块搬入。**若真机 RE ⇒ 先查这条**。 |
| R3 | **`SMALL_US == 1` 的等价性只有算术证明**（§3.1），没有跑过。 | 门禁 2/3/4 的 µs 型用例在 `bn=1` 下与「CSR 从不接管」时逐字节相同 ⇒ 语义无差；`bn` 门是纯标量比较。**若 µs 格真机出现「本来该走 v2022/v2025 臂却走了 CSR」，那只能是 `a.bn >= 40` 而 host 侧 `cap = 20` 被违反 ⇒ 查 host tiling**。 |
| R4 | **c3 会被 CSR 接管**（`seg == false`、`bn == 40`）。这是 `v2023` 的既有行为，不是本包新增。 | §6 c3 行。 |
| R5 | **体积**：379 728 B / 380 000 B，余量只有 272 B。任何后续「加一行注释」都可能破线。 | 加东西前先跑 `_build.py`（它打印总量），或直接删本文件里的说明。硬红线 390 000 B 仍有 10 KB 余量。 |

---

## 8. 复现（本包是怎么长出来的）

```powershell
# 注释裁剪（幂等：输入是 blk/ 里的上一版块文件，输出下一版；代码行零改动）
python -X utf8 -B build\v2026_grand\_trim.py    # csr_block.txt        -> csr_block_trim.txt
python -X utf8 -B build\v2026_grand\_trim2.py   # …_trim.txt           -> …_trim2.txt
python -X utf8 -B build\v2026_grand\_trim3.py   # …_trim2.txt          -> …_trim3.txt
python -X utf8 -B build\v2026_grand\_trim4.py   # …_trim3.txt          -> …_trim4.txt
# 组装（整目录从 v2025 复制 → 换 RadiusUbDirect 体 → 插 CSR 块/DevSyncAll/调用点 → 打 md5）
python -X utf8 -B build\v2026_grand\_build.py
# 结构自检（字节数 / CRLF / 控制字符 / 与 v2025 的 13 个 diff 区块）
python -X utf8 -B build\v2026_grand\_verify.py
# 七道门禁
python -X utf8 -B build\_prefire_check.py ops/radius/v2026-grand-us4-csr
python -X utf8 -B build\_suite_vec.py    v2026-grand-us4-csr
python -X utf8 -B build\_suite_cells.py  v2026-grand-us4-csr
python -X utf8 -B build\_suite_seg.py    v2026-grand-us4-csr
python -X utf8 -B build\v1032_pc.py      v2026-grand-us4-csr 40
python -X utf8 -B build\v2026_grand\test_csr40.py
python -X utf8 -B build\v2026_grand\test_c2_bx.py
```

⚠️ `_build.py` 会**先 `rmtree` 本包目录再重建**（只针对 `ops/radius/v2026-grand-us4-csr`，
里面断言了绝对路径后缀）。它**只读**其它包，不写任何冻结区。

---

## 9. 硬约束自检

* 只上传 4 个文件；`workspace_bytes = 0`（`op_host/radius.cpp` 与全仓同 md5）。
* 源码 **379 728 B < 390 000 B**（且 < 380 000 B）。
* 全部文件 `\r\n == 0`；无控制字符；无 `(float)(<无符号表达式>)` 强转；无 `PRINTF` / `getenv`。
* **没有**修改 `v2014` / `v2019` / `v2022` / `v2023` / `v2025` / `v2016` 等任何既有包，
  也没有改 `tools/` / `data/` / `refs/` / `AGENTS.md` / 既有脚本；**无任何 git 写操作**。
* 本包 `sid：未发`。
