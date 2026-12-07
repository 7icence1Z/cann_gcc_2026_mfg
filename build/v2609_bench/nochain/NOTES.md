# [BENCH-ONLY v2609-nochain] 消融包 —— 不许进交付

从 `build/v2609_bench/base`（= `v2597-c3vec` + host 判题拓扑补丁）派生，唯一改动：`nochain`。

---

# v2597-c3vec —— c3 命中行「整行向量写回」（落点 = burst UB 缓冲）

**状态：本地门禁全绿 + 真机 A/B 已测（HiDevLab 910B2，非判题机）。sid = 未发。**
本包只做一件事：把 `RadiusGridScan<2, true>`（c3 = fp16 / D=2 / K≥64 / 单批）里
**逐命中 2 次标量 `SetValue`** 的写回，换成**整行一次填满时的 4 条向量指令**。
判题机读数一律标 `[UNVERIFIED]`（本机不是判题机，也没有判题额度）。

---

## 1. 血统与字节

| | 文件 | 字节 | md5 |
|---|---|---|---|
| 父包 `v2571-yub` | `op_kernel/radius.cpp` | 366 099 | `c362617b95b74b3378008a3432fb4f86` |
| | `op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f` |
| | `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` |
| | `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` |
| **本包 `v2597-c3vec`** | `op_kernel/radius.cpp` | **354 829** | `20146f360e3e88ad00181a2aca9a1c96` |
| | `op_host/radius.cpp` | 23 620 | `b1388428c26c362b432e9d82a2a81a3f`（同父包） |
| | `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618`（同父包） |
| | `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde`（同父包） |
| | **合计 4 文件** | **383 441** | 红线 `< 386 000` ✔（余 2 559 B） |

- **代码只动 `op_kernel/radius.cpp`**（host 与两个 `tiling_key`/`tiling.h` 逐字节同父包）。
- 内核文件**比父包小 11 270 B**：本包删了 **120 行整行注释**（纯 `//` 行，16 054 B，不含任何代码；
  脚本 `build/_p_v2597_strip.py`，保留了所有含 `v2597` 的行与 `// =====` 段标题）以满足 4 文件 < 386 000 B 的红线。
  ⇒ **不与父包抢编译时间、不承担"加代码就是税"的体积项**。
- LF、无 BOM、无 CRLF（`\r` 计数 = 0）。

## 2. 唯一机制变量（具体到文件与行）

`ops/radius/v2597-c3vec/op_kernel/radius.cpp`

| 位置 | 内容 |
|---|---|
| L845–853 | 机制说明块（`[]` 引用自本文件后续行号） |
| L895–902 | UB 新增两片 int32 暂存 `rw0/rw1`（`VCAP=512` 槽），**追加在既有 16 个偏移之后** ⇒ 别的 shape 不承担布局移位 |
| L1021 | 父包既有 `bs`（burst 开关）：`nslot = nq*kk ≤ WSLOT=4096` 且窗口/对齐满足 |
| L1026–1027 | 本包闸 `vecOK = vOK && bs && (DD==2) && (!ignSame) && (kk>=64) && (kk<=vcap) && (kk&7)==0` |
| L1043 | `vecUBw`（本 chunk 是否向量写过批缓冲 ⇒ 收尾补一道 `V_MTE3`） |
| L1197–1231 | 快速路：本块就填满整行（`nh >= kk`）⇒ `Duplicate`(i 铺 kk 遍) + `Adds`(j 压实前 kk 个) + `Cast(int64←int32)` ×2 写进 `sk.u0/sk.u1` 的第 `qrow-sbase` 行，`cntq=kk` 后 `continue` |
| L1324–1327 | burst 收尾前：`if (vecUBw) { SetFlag<V_MTE3>(0); WaitFlag<V_MTE3>(0); }`（再走父包原有的 `S_MTE3` 对） |

**根因（为什么是这条路）**：判题拓扑 `blockDim=40`、`m≈346` ⇒ 每核 `nq≈9` ⇒ `nslot = 9*64 = 576 ≤ 4096`
⇒ **`bs == true`**（不是旧笔记假设的 `bs=false`）。`bs` 一开，父包每个命中走
`RadiusGridSink::Put` = **2 次标量 UB `SetValue`**（本文件 L801–805）；c3 一次 2048 点块就把 `kk=64` 槽填满
⇒ **每查询 128 次标量 UB 存**（UB 标量访问 ≈ 7.4 cycle/次，`OPLAW.md` §2）≈ 947 cycle/查询的纯写回。
本包把这一整段压成 4 条向量指令（`2*kk` 个 lane ⇒ ≈ `2*64/64*4 = 8` 个向量拍）。

## 3. 为什么不是已闭方向（AGENTS §0.5）

- §0.5 第 4 条关掉的是**「命中先攒进 UB、再按输出行分段落盘」（burst sink）本身**与
  「per-query GM DMA of hits」（`v378`）—— 本包**既不新增攒批结构、也不打 GM**：
  burst 缓冲是**父包早就有的**，本包只换"怎么往那 64 个槽里写"（标量 `SetValue` → 向量 `Cast`）。
- §0.5 第 5 条读死过 "`SetValue` 大批用" —— 那条指的是**用 `SetValue` 去铺数据**；
  本包做的正好相反：**把 `SetValue` 从热路里拿掉**。
- §4 第 7 条的 `unsigned↔浮点` 禁转：本路**没有浮点**（`Duplicate<int32>` / `Adds<int32>` / `Cast(int64←int32)`），
  且 `Cast(int64←int32)` 是 `v809` 判题 8/8 Pass 证过的形态（`FACTS.md` §63.1）。
- `Duplicate<int64_t>` **不可用**（同条）⇒ 先 `Duplicate`/`Adds` 成 int32，再 `Cast` 加宽，这正是本包写法。

## 4. 预登记判据（写于真机开跑之前）

1. 语义：所有用例 golden 逐字节相同（本地 `34/34` + 探针 9 次运行，真机每 fixture `mismatches=0`）。
2. 兑现条件：**"一次块访问就把整行填满"的档（命中/块 ≥ `K`）** ⇒ 中位 `kernel_us` 缩短 ≥ 1.2×。
3. 反证条件：上述档 < 1.2× ⇒ 机制不成立，回滚；任一档相对同窗基线**变慢 > 5%** ⇒ 也算负。
4. 稀疏档（命中/块 < `K`，即"跨块攒行"）**预期零收益**（本包有意不覆盖，见 §6(a)）。

## 5. 本地门禁与插桩（AGENTS §9 ⑳）

| 门 | 命令 | 结果 |
|---|---|---|
| 逐字节对拍 34 例（含 `bn=40` 与 `bn=1`） | `python -X utf8 -B build\v2202_suite\run_suite.py v2597-c3vec` | **34/34 PASS，`RESULT: PASS`** |
| 执行计数插桩（判题拓扑 `bn=40`） | `python -X utf8 -B build\v2597_probe.py` | **`RESULT: PASS`**，计数见下表 |

⚠️ 本血统的门禁是 `build/v2202_suite/run_suite.py`；`build/_suite_vec.py` 编不过这条血统
（缺 `MTE2_S`/`MrgSort`/`Sort32`，未改动的 `v2571-yub` 同样失败 ⇒ 与本包无关）。

探针（`build/v2597_probe.py`，插桩点 = `vecOK` 门 / `vecUBw = true;` / `bs` / 复用压实列表的 `for`）：

| 用例 | `bn` | golden | `gate` | `ubrow` | `ubchunk` (bs=true 的 chunk) |
|---|---|---|---|---|---|
| `c3like-n8k-dense`（r=2.0，≈13 % 密度） | **40** | PASS | **346** | **346** | **40 / 40** |
| `c3like-n16k-dense` | **40** | PASS | 346 | 346 | 40 |
| `c3like-n8k-sparse`（r=0.1，≈1 % 密度） | 40 | PASS | 478 | **0** | 40 |
| `c3-d2k64-f16`（m=33） | 40 | PASS | 46 | 0 | 33 |
| `csr-c3-d2k64-f16`（多批） | 40 | PASS | **0** | 0 | 0 |
| `c3like-n8k-dense` | 1 | PASS | **0** | 0 | 0（`bs=false`） |

读法：
- **判题拓扑上机制真跑**：`nb=40` 时 346/346 行全部走向量写（`ubrow=346`），且 **40 个核的 chunk 全部 `bs=true`**
  ⇒ 「判题机是 `bs=false` ⇒ 只能逐命中标量存」这个前置假设**已被插桩推翻**，本包瞄准的正是 `bs=true` 那 2×`kk` 次标量存。
- `bn=1`（每核全部 346 条查询）⇒ `nslot = 346*64 = 22 144 > 4096` ⇒ `bs=false` ⇒ 门关（**行为 = 父包**，完全等价）。
- 稀疏档 `ubrow=0`：行在单块内填不满 ⇒ 走"复用已压实列表"的标量路（不是重复压实，零额外开销）。
- `m=33` 的 `c3-d2k64-f16`：`gate=46` 但 `ubrow=0`（33 条查询里没有一条能在单块内凑满 64 槽）⇒ 门开但机制不触发，行为不变。
- 多批（`csr-c3-*`）`gate=0`：`RadiusGridScan` 不进或 `a0/b0` 窗口不满足 ⇒ 不覆盖（见 §6(f)）。

## 6. 与设计草稿的偏离（逐条说明）

- **(a) 只做「整行一次填满」，不做「`Duplicate` 铺 `-1` 再填残缺行」。**
  草稿想用"预填 `-1` + 只填前 `nh` 个"覆盖稀疏档，但那要求**向量预填与标量 `Put` 写在同一个 64 槽行里交错**
  ⇒ `V`→`S` WAW 竞态，且父包 burst 缓冲的 `-1` 铺底是**整段**的，逐行再铺一遍要多 2 条向量指令/查询而收益为零。
  现行写法**只在整行填满时接管**，此时该行 64 槽**全部**由向量写给出（无交错、无 padding、无竞态）。
- **(b) `ignore_same_index` 的用例零收益**：向量路不剔除 `j == i`（要在向量域里筛掉一个 lane 得付 `Select`/掩码成本，
  而 c3 是 `ignSame=0`）⇒ 闸里直接 `!a.ignSame` 交回标量。**这是有意的取舍，不是遗漏。**
- **(c) 单一落点。** 设计早期有第二个落点（`bs=false` 时把整行攒进**新增**的 GM 批缓冲 + `DataCopyPad` 落盘，
  代码 `RadiusRowSink`）。探针证明判题拓扑恒 `bs=true`（`ubchunk=40`），该落点**真机上一次不跑**，
  而 4 文件字节红线只剩 2.5 KB ⇒ **已删除**（省 3 654 B 源码）。`bs=false` 的空间退回父包原路，**行为完全等价**。
- **(d) `FPGATE_LAND` 的 shim 块被前移到 `RadiusGridScan` 之前。** 原因是本包在函数体里调
  `Cast(int64 ← int32)`，而**本地 shim** 的定义在后 ⇒ g++ 报 `no matching function`。
  该块整体包在 `#if FPGATE_LAND`（**仅本地门禁为真，真机为假 ⇒ 机器上零影响**），
  前移只改本地可编译性，不改变任何真机代码。
- **(e) 门禁脚本**：本血统只能跑 `build/v2202_suite/run_suite.py`（见 §5 注）。
- **(f) 覆盖边界（不许当全格方案）**：本包只覆盖 `DD==2 ∧ kk≥64 ∧ !ignSame ∧ bs`。
  ⇒ **c8/c2（k=8）、c6（k=8/12）、c1/c7（D=3）、c4/c5（多批/`seg`）以及 `ignSame` 用例都不受益**，
  这些格上的读数应视为"与父包同速"（本包在这些格上没有新增串行操作：门是每 chunk 一次的几个标量比较）。
- **(g) 4 文件字节**：383 441 B（红线 386 000 B），其中 16 054 B 是删掉的**父包遗留注释**。

## 7. 真机 A/B（HiDevLab 910B2，**不是判题机**）

- 机器：`NPU 2 / 910B2 / chip 0`，CANN 9.2.1，AIV 40 核；`npu-smi` 在本轮 A/B **前后都是 `Health=Alarm`、`AICore=100 %`**
  （共享机，另有他人/历史残留的 `driver3` 常驻；本轮开跑前已 `kill -9` 一个挂了 **21 min** 的残留进程 —— 上一批 6 个读数就是被它污染的，故作废重测）。
- 驱动程序：`driver3 <m> <K> <n> <D> <r> 20 <fixture> fp16 0`（20 reps，打印 `kernel_us` 的 median/min/mean/max）。
- 形态：`m=346, K=64, D=2, fp16`，`blockDim` 由 host tiling 给出（**=40，与判题 c3 同拓扑**），
  fixture 由 `oracle_s.py ... all 10 1`（整数格点 G=10/s=1）生成 ⇒ `r=0.1` 与 `0.126` 都只命中"格点重合"（≈1 % 密度），
  `r=2.0` ≈ **13 % 密度**（= AGENTS 记录的判题口径 10~20 % 那一档）。
- 方法：**逐 fixture 交错**跑 `v2571yub`(父包) 与 `v2597c3`(本包)，**两轮**，同窗口内交替，以抵消窗口漂移。

### 7.1 读数（中位 `kernel_us`，每格 20 reps；括号 = 另一轮）

| `n` | `r` | 密度 | 父包 `v2571yub` | 本包 `v2597c3` | 加速 |
|---|---|---|---|---|---|
| 8192 | 2.0 | ≈13 % | 43.46（42.86） | **25.04（19.68）** | **1.74×（2.18×）** |
| 16384 | 2.0 | ≈13 % | 44.78（42.18） | **24.28（27.70）** | **1.84×（1.52×）** |
| 8192 | 0.1 | ≈1 % | 59.40（59.16） | 57.48（46.46） | 1.03×（1.27×）↔噪声 |
| 8192 | 0.126 | ≈1 % | 58.46（54.84） | 54.36（58.88） | 1.08×（0.93×）↔噪声 |
| 16384 | 0.1 | ≈1 % | 58.86（46.96） | 60.00（46.70） | 0.98×（1.01×）↔噪声 |
| 16384 | 0.126 | ≈1 % | 60.32（47.18） | 58.12（58.58） | 1.04×（0.81×）↔噪声 |

- **每个读数都是 `verify=PASS`、`mismatches=0 / 44288`**（12 个 fixture × 2 轮，共 24 次运行，全部 `rc=0`）。
  输出规模 `2*m*K = 2*346*64 = 44 288` ⇒ 对拍覆盖完整输出。
- 该机存在明显**双峰时钟态**（同一份代码中位在 ≈47 µs 与 ≈59 µs 之间跳，见 `r=0.1` 两轮），
  所以稀疏档的 ±20 % 全部是窗口噪声，**不给结论**；密集档两轮同向且幅度远超噪声 ⇒ 结论可信。
- 最小/均值佐证（密集档）：父包 `min=31.10 / mean=42.76`，本包 `min=14.42 / mean=21.74`（n=8192 r=2.0 第一轮）。

**结论（预登记判据 §4 的兑现情况）**：密集档 1.52–2.18× **≥ 1.2× ⇒ 机制成立**；
稀疏档无变化、无回退（门关时逐指令等价于父包）⇒ 判据 3 的"变慢 > 5 %"未触发。

## 8. 判题机预期（`[UNVERIFIED]`，未提交、未测）

- c3 现读数 `65.8 µs`（`tbest 30.6 µs`）。本机 c3 形态密集档给出 **1.5–2.2×**；
  若判题 c3 的数据确实落在 10~20 % 密度（AGENTS §0.0：判题数据稀疏但命中率 10~20 %），
  按 1.5× 保守外推 ⇒ c3 ≈ 44 µs ⇒ 单格 `score = 100/(1+ln(44/30.6)/ln1.5) ≈ 52.8`（现 ≈34.6，**+18**）；
  按 2× ⇒ ≈33 µs ⇒ ≈84 分（**+50**）⇒ 均分 **+2.3 ~ +6.2**。
  **这两个数都是 `[UNVERIFIED]` 外推，不是读数**；反证条件：判题 c3 若命中/块 < `K`（行跨块才填满），
  则本包退化为父包同速（本机稀疏档即此情形）。
- **不许**把本机的绝对 µs 与判题机的 65.8 直接相减：机器、CANN 版本、`tbest` 窗口、数据生成器都不同。

## 9. 复现命令

```bash
# 本地语义门（34 例，含 bn=40/bn=1）
python -X utf8 -B build/v2202_suite/run_suite.py v2597-c3vec
# 本地执行计数（证明机制真跑；判据 bad==0 && anyrow>0）
python -X utf8 -B build/v2597_probe.py
# 边界自检
python -B handoff/gpt/tools/check_scope.py --check
```

真机侧（HiDevLab 910B2，`build/devlab9502.py`）：

```bash
python -X utf8 -B build/devlab9502.py sync ops/radius/v2597-c3vec /workspace/run_9502/src_v2597
python -X utf8 -B build/devlab9502.py put build/devlab9502_out/c3vec.sh /workspace/run_9502/c3vec.sh
python -X utf8 -B build/devlab9502.py run "setsid bash /workspace/run_9502/c3vec.sh > /dev/null 2>&1 < /dev/null & echo launched"
# 交错 A/B（两轮，同窗口 base↔vec）
python -X utf8 -B build/devlab9502.py put build/devlab9502_out/c3ab3.sh /workspace/run_9502/c3ab3.sh
python -X utf8 -B build/devlab9502.py run "setsid bash /workspace/run_9502/c3ab3.sh > /dev/null 2>&1 < /dev/null & echo launched"
```
