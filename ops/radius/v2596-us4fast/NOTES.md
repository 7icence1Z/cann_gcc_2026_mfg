# v2596-us4fast —— 入口减差：薄路径逐核预判表（P1）+ 一道全屏障改精确旗（P2-safe）

> **一句话**：把 `radius()` 入口「每核自己从 tiling 里推一遍 `q0/q1/对齐/容量/闸」的那 6 次
> GM 标量读 + 2 次 32 位除法 + ~10 条分支」，换成 **host 一次算完、kernel 只读 2 个 8 B 字**。
> 语义**逐位不变**（`build/us4fast/verify_us4.py` 用 118 万点穷举证完），只省入口串行价。

---

## 0. 血统与身份

| | |
|---|---|
| 血统包（父包） | **`ops/radius/v2571-yub`**（冻结，本包**未改动它一个字节**） |
| 父包 4 文件 md5 | kernel `c362617b95b74b3378008a3432fb4f86`(366 099 B) / tiling `1036a15004028cf2b3069319c56a7618`(1 562 B) / key `afada4ae46bf3485043760dd0bd40bde`(3 430 B) / host `b1388428c26c362b432e9d82a2a81a3f`(23 620 B) ⇒ 合计 **394 711 B** |
| 本包 4 文件 md5 | kernel `f0e97103e7fe09e205cca8a5e023b465`(345 497 B) / tiling `28ddfd862c53c09e7c8a28b2a1169fdf`(3 447 B) / key `afada4ae46bf3485043760dd0bd40bde`(**与父包逐字节相同**) / host `eafbc7aca74284818198732620af95fa`(30 219 B) |
| 本包四文件合计 | **383 434 B < 386 000 B**（lead 口径「< 386 KB」按十进制执行，余 **2 566 B**；也低于 AGENTS §3 的 `< 390 KB` 硬线 399 360 B，余 15 926 B） |
| 判题 sid | **未发**（本会话不做提交；任何"更快"的说法在没有真机复测前一律带 `[UNVERIFIED]`） |

---

## 1. 唯一变量：入口侧「谁来算 `q0/q1/能不能跑`」

### 1.1 改动前（父包 `op_kernel/radius.cpp` 的 `radius()` 入口）

薄路径在**每个核**上重复做一遍 host 早就算过的事：

1. **6 次 8 B GM 标量读**（`tg8[0..5]`，offsets 0/8/16/24/32/40）取 `n,m,d,k,bx,by`，
   再从槽 6/7 取 `isFp16/ignoreSame`（`w3`）—— 共 `6 × 73 = 438` cycle ≈ **0.243 µs**
   （单价 73 cycle/次，`OPLAW.md` §2）；
2. `fm32*bid/bn32`、`fm32*(bid+1)/bn32` **两次 32 位除法**；
3. `kAli → qa → kpad0 → maxNq` 的对齐/容量闸，`nq<=0` 的零槽分支，`nq<=16 && nq*fk<=1024`
   的容量分支 —— 约 **10 条标量分支**；
4. 全部通过后才填 `RadiusCoreArgs fa` 调 `RadiusSmallDirect`。

### 1.2 改动后（本包）

**host 一次算完**，把「本核该不该跑、`q0/q1` 是多少」写成 **64 × 8 B 的逐核记录**
`thinRec[bid]`，外加一个 8 B 元字（`thinMetaLo/Hi`）；kernel 每核只读 **2 个 8 B 字**
（元字 + 自己那一条）= `2 × 73 = 146` cycle ⇒ **净省 292 cycle ≈ 0.16 µs**，
再省 2 次除法与 ~10 条分支 ⇒ **预期 ≈ −0.20 µs `[UNVERIFIED]`**（见 §5 预登记）。

三个新字段**追加在 `RadiusTilingData` 末尾**（只追加、不重排，旧 ABI 前缀逐字节不动）：

| 偏移 | 字段 | 含义 |
|---|---|---|
| 48 | `uint32_t thinMetaLo` | bit0..11 `n`；12..18 `k`；19..25 `blockDim`；26 `ignoreSame`；27..28 `d-2`；**bit31 = 1 ⇒ 本发有预判表** |
| 52 | `uint32_t thinMetaHi` | `r2` 的 float 位型（小端 ⇒ 它是 offset 52..55；`uint64` 读一次覆盖 48..55） |
| 56 | `uint64_t thinRec[64]` | 每核一条：bit0..15 `q0`；16..31 `q1`；32..47 `ze = m*k`；48..49 `code` |

`sizeof(RadiusTilingData) = 568`（48 + 8 + 512），8 B 对齐，`static_assert` 钉死 offset 48 / 56。

`code` 三值语义（**安全攸关**）：

* `0` ⇒ 本核 `nq <= 0`，直接 `return`（与 `KernelRadius::Process()` 的 `q0 >= q1` 同义：本核零槽，不写任何东西）；
* `1` ⇒ 本核跑 `RadiusSmallDirect`（host 已按它**自己的入口闸**逐条判过，见 §3）；
* `3` ⇒ 本核走厚路径（= 父包行为，逐字节不变）。

### 1.3 精确改动点

| 文件 | 位置 | 内容 |
|---|---|---|
| `op_kernel/radius_tiling.h` | 结构体末尾 | `thinMetaLo` / `thinMetaHi` / `thinRec[64]` + 位域说明 |
| `op_host/radius.cpp` | **L256 起** `[v2596-us4fast · P1]` 段（`SetBlockDim` 之后） | 逐核预判表构造器；`thinShape` 形状闸 → `kAli/qa/kpad0/maxNq` → 逐核 `q0/q1` → 镜像 `RadiusSmallDirect` 的入口闸 → 写 `thinRec`/`thinMetaLo`/`thinMetaHi` |
| `op_kernel/radius.cpp` | **L6047** `RadiusLoadTilingU64()` | 一次 8 B 取数助手；`(uintptr_t)tiling & 7` 时退化为 2 次 4 B（与父包对齐分支同构） |
| 同上 | **L6064–6066** | `sizeof == 568` / `offsetof(thinMetaLo)==48` / `offsetof(thinRec)==56` 三条 `static_assert` |
| 同上 | **L6093–6152** | 新薄路径：读元字 → `tOn` → 校验 `GetBlockNum()==tBn`、`bid<64`、`out&63==0`、`x&31==0` → 读 `thinRec[bid]` → `code==0` return / `code==1` 调 `RadiusSmallDirect` 并 return / `code==3` 落到厚路径 |
| 同上 | **L6186** | `const uint64_t w3 = (tOn ? (uint64_t)tg8[3] : tMeta);` —— 有表时槽 6/7 由元字**顶替**，于是"无表"路径的读入**条数一个不加**（6 次） |
| 同上 | **L2600 区** | **P2-safe**：`PipeBarrier<PIPE_ALL>()` → `SetFlag/WaitFlag<HardEvent::S_V>(0)`（理由见 §4） |

**被删掉的父代码**（净 −3 407 B 于 kernel）：旧的 6 次 8 B 读块中的 `w3` 一行、旧的整段
`if constexpr (SMALL_US)` 薄路径（`fastOK` + 两次除法 + 对齐/容量闸 + `fa` 填充 + 四种
`RadiusSmallDirect` 分派，`build/us4fast/RADIUS_COMMENTS_ARCHIVE.md` 有全文归档）、
以及 `sizeof==48u` 那条旧断言。**`RadiusSmallDirect` 本体一个字节没动**。

### 1.4 为什么"无表"时不多读一次（同位置换的关键）

host 在**没有**预判表时，把 `thinMetaLo/Hi` 写成 `isFp16` / `ignoreSame` 的**逐字副本**。
`isFp16 ∈ {0,1}` ⇒ 元字 bit31 恒 0 ⇒ kernel 的"有表"判据**不可能误判**。
于是这次 8 B 读可以**顶替**父包 offset 24 那次读（原来读 `by,isFp16`+`ignoreSame,r2` 那段窗口），
⇒ ms 四格（`SMALL_US == 0`，host 逐字不发任何表）的**读入条数与父包完全相同**。

---

## 2. 为什么这不是已封方向

* 已闭清单里与入口相关的是 **`p00entry`（执行符号 −96.7% ⇒ 热态 0 收益）** 与
  **`v385-onekey`（单枚举编译，`.o` −48.5% ⇒ −0.70 分）**：这两条改的是**代码体积 / 符号**，
  而本包改的是**每核入口的串行 GM 读条数与除法**——`OPLAW.md` §2 的计价对象，不是体积。
  反证也清楚：AGENTS §0.7 第 5 条「税不按字节、按每查询/每核净增的串行操作数」。
* **`v623-entryfloor`（5.090 µs）**证明入口地板本身有 5.09 µs 的价，但它是"进 `Process` 即 return"，
  从未分离"入口那 438 cycle 的 tiling 读"这一项；本包是**第一次**把这个 0.243 µs 单独摘出来。
* 不是 **blockDim 调参**（`v1702-bd20all` 已闭）：`blockDim` 一位不动。
* 不是 **tiling 结构体瘦身 / 常量下发**：结构体只追加、不重排；下发量从 48 B 变 568 B
  （**多 520 B 的一次 GM 写 + `RadiusTilingData` 按值拷贝**），这是本包**唯一负项**，见 §5 风险。

---

## 3. host 的闸与 `RadiusSmallDirect` 的闸**逐条对齐**（这是正确性的全部）

host 只有在下面**全部**成立时才给 `code = 1`（其余一律 `3`，退回父包行为）：

1. **形状**：`SMALL_US==1 ∧ bx==1 ∧ 64≤n≤2048 ∧ 1≤m≤65535 ∧ 1≤k≤64 ∧ d∈{2,3} ∧ r>0 ∧ r2≤FLT_MAX ∧ 1≤blockDim≤64 ∧ m*k≤65535`；
2. **入口对齐/容量闸**（父包 `kAli` 支）：`(m*k) % 4 == 0 ∧ (⌈m/bn⌉+qa)*kpad8 ≤ 1024`；
3. **零槽**：`nq ≤ 0 ⇒ code = 0`；
4. **容量**：`k%8!=0` 或 `(nq≤16 ∧ nq*k≤1024)`；
5. **写窗对齐**（`RadiusSmallDirect` L2392/L2395/L2410 的两条 `& 31` 检查，父包薄路径传的是
   `a0=0, b0=ze, a1=0, b1=ze`）：`(q0*k) % 4 == 0 ∧ (q0*k + m*k) % 4 == 0`。

`bx==1` 这一条不是随便选的：`RadiusSmallDirect` L2374 的闸是
`(!a.seg) || (a.bx==1) || segA`，而父包薄路径给 `a.seg = (bx>1)||(by>1)`、`segA` 恒 `false`
⇒ **放行条件恰好等价于 `bx ≤ 1`**。所以 c2（`bx>1`）在父包里**本来就永远过不了这道闸**
（白付 438 cycle + 一整段闸，再落回厚路径）；本包直接不发，c8（`bx==1 ∧ by>1`）照发。
`verify_us4.py` 的穷举把这条**逐点核过**：`bx>1` 时"父包能跑而本包退厚"的实例数 = **0**（§6）。

`fa` 里 `m=0`、`bx=1`、`by=1`、`seg=false`、`r=1.0f` 是**安全填充**：这五个字段在
`RadiusSmallDirect` 体内只被入口闸和 `if (segA)` 死支（`segA` 是 `const false`）读取，
已在 §6 的字段扫描里核实过（`a.m`/`a.bx`/`a.by` 在 2346–3057 区间只出现在闸与死支）。

---

## 4. P2-safe：一道全屏障 → 精确旗（**不计收益**）

`RadiusSmallDirect` 里「标量补毒 → `Duplicate`」那道 `PipeBarrier<PIPE_ALL>()` 改成
`SetFlag/WaitFlag<HardEvent::S_V>(0)`。三条理由：

1. 这一段真正需要的**只有** S→V 一个方向（前面是 `SetValue` 标量写 `c0/c1`，后面是 `Duplicate` 向量写）；
2. 两者落点**不相交**：标量写 `[nvu, nvu8)`、`Duplicate` 从 `nvu8` 起，而 `nvu8 = (nvu+7)&~7`
   ⇒ 恰好 32 B 块对齐 ⇒ 永不重叠（所以连"同一个 32 B 块被两边各写一半"的风险都没有）；
3. 同文件已有 8 处 `SetFlag/WaitFlag<HardEvent::S_V>(0)` 先例（L524/L665/L1638/L2552/L2736/L2923/L2996/L5371）。

**收益量级：一道全屏障 ≈ 1.04 cycle（`OPLAW.md` §2 律 1）⇒ 本行在真机上测不出来**，
按 AGENTS §5 第 3 条「不要预测 Δ<2% 的收益」，本包**不把 P2 计入任何收益**，
它只算"少一条串行依赖"。

`≤7` lane 的标量投毒循环**保留不动**：删掉它要依赖 `GatherMask` 的 `maskCount` 语义，
而那份语义本地 shim 无排序/无计数模型 ⇒ 属不可验证改动，按纪律不做。

---

## 5. 预期增益与**预登记判据**（未上真机前全部 `[UNVERIFIED]`）

| 项 | 值 | 依据 |
|---|---|---|
| 省掉的 GM 标量读 | 6 → 2 次/核（−292 cycle） | 73 cycle/次（`OPLAW.md` §2） |
| 省掉的 32 位除法 | 2 条/核 | 父包 `fm32*bid/bn32`、`fm32*(bid+1)/bn32` |
| 省掉的分支 | ~10 条/核 | 对齐/容量/零槽三段闸 |
| **净预期** | **µs 四格 −0.15 ~ −0.25 µs** | 0.243 µs 的读数差 − 多出的 520 B tiling 拷贝税 `[UNVERIFIED]` |
| 负面项 | 每发多写 520 B tiling（+ 结构体按值拷贝） | 一次，按 GM 写计；`t0` 不含此项 |
| 不动 | ms 四格（`SMALL_US==0` ⇒ 不发任何表，读入条数与父包相同） | §1.4 |

**预登记判据（先写死，后上机）**：

1. **兑现**：µs 四格 A/B（同机同榜单窗口）**逐格都在噪声内或更快**，且 `c1` 或 `c7` 至少一格
   **≤ −0.10 µs**（`v1` 的逐格重复性：c1 ±0.05 / c7 ±0.15 / c8 ±0.05 / c2 ±0.18 µs）。
2. **反证（任一条成立即判负，包作废）**：
   * 任一格 **+0.15 µs 或更慢**；
   * **ms 三格任一格变慢 > 0.5%**（说明 520 B tiling 拷贝的税真的存在，且不为 µs 四格的收益埋单）；
   * 出现任何 **WA / RE**；
   * `c1` 与 `c2` 同时不动（⇒ 机制没被兑现，别拿窗口当解释）。
3. **不许**用"分数"判，只逐格比 µs（AGENTS §2 第 3 条、§9 ②）。

---

## 6. 本地门禁（全绿，逐个可复跑）

```
python -X utf8 -B build\us4fast\verify_us4.py     # 本包自检（三段）
python -X utf8 -B build\_suite_vec.py v2596-us4fast   # 常设 29 用例（见下方"零覆盖"说明）
python -B handoff\gpt\tools\check_scope.py --check    # 边界自检
python -X utf8 -B build\devlab9502_static.py v2596-us4fast
```

`verify_us4.py` 三段与结果：

* **A 等价性穷举**：118 万 1 952 个比较点（`n∈{63,64,256,1024,1770,2048,2049} × m∈{1,2,20,28,75,128,511,512}
  × d∈{2,3} × k∈{1,4,8,16,31,32,63,64,65,128} × bn∈{1,8,12,14,19,20,40,48} × 3 种对齐`
  外加 c1/c2/c7/c8 四种判题形态 × `r∈{0,1,2,6}`）：
  本包动作分布 `RUN 53 274 / THICK 503 640 / ZERO 28 062`；
  **"本包 RUN 而父包不 RUN"= 0 处**、`RUN` 时 `q0/q1` **逐位相同**、
  **"父包能 RUN 而本包退厚"= 0 处**、`Σnq == m` 全成立。
* **B 静态红线**：四文件 383 434 B / CRLF·裸 CR·BOM·U+FFFD·控制字符 全 0；
  无 `PRINTF`/`getenv`；`GetWorkspaceSizes(1)[0] = 0`；`sizeof==568` + 两条 `offsetof` 断言在；
  AICore 禁的 `(float)(unsigned…)` 扫描 0 命中。
* **C 两列 TU 编译**：A 列（标量链）与 **B 列（`RADIUS_HAVE_VEC`，含本包 P1/P2 新代码）都 OK**。

### ⚠️ 关于 `_suite_vec.py`：本血统下它对 P1 **零覆盖**，且父包同样编不过

两条必须先讲清，否则"29/29"是假绿灯：

1. **驱动不进 `radius()`**：`build/research/2dtile/drv.cpp` 直接调 `RadiusRunRange<DD,FP16>(a)`，
   从不构造 `RadiusTilingData`、也从不进 kernel 入口 ⇒ 入口取数与预判表**一次都不会执行**。
2. **B 列在 shim 下本来就编不过**：`shim2dt.h` 从来没有 `MrgSort` / `MrgSortSrcList` / `Sort32`
   （`RadiusQueryCells`/`RadiusGlobalCSR` 在用），也没有 `HardEvent::MTE2_S`（父包 L2649 在用）。
   **父包 v2571-yub 逐字复现同一批报错** ⇒ 这是脚手架的历史缺口，不是本包引入。
   本包用 `build/us4fast/sort_stub.h`（空桩 + `#define MTE2_S MTE2_V`）把 B 列**编过**，
   但**只用于编译检查**：桩里排序是空实现 ⇒ 拿它跑出来的字节没有语义，**不做 A/B 对拍**。

⇒ P1 的本地证据 = **A 段穷举（语义）** + **C 段编译**，性能证据**只能来自真机**。

---

## 7. 体积账与注释压缩（可审计）

| 阶段 | 4 文件合计 | 说明 |
|---|---|---|
| 父包 v2571-yub | 394 711 B | 385.5 KiB |
| 拷包后（未改） | 394 711 B | — |
| P1 + P2 写入（kernel 366 099 → 362 692，host 23 620 → 30 300） | 399 869 B | 超 386 000 |
| 删整行注释 run（第 1 批，27 run / 15 232 B） | 384 637 B | 脚本 `build/us4fast/trim_comments.py` |
| 删整行注释 run（第 2 批，5 run / 1 963 B） | 382 674 B | 同上 |
| 放宽 host `m` 界（511 → 65535）+ P2 | **383 434 B** | 现态 |

压缩策略**沿用 lead 自己在 `build/c5_arch/trim_comments.py` 里定的那套**（该脚本的 `BUDGET = 386 000`
就是"四文件合计 < 386 KB"这条口径的来源）：

* 候选 = 连续 ≥ 2 行的**整行注释** run；**非注释行逐字节不变**（脚本内 `assert others_after == others_before`）；
* 优先级 = **最老的 `[vNNNN]` 优先删**（越老越可能已被后续包覆盖），同年龄先删字节多的；
* 保护字样：`CORE-BEGIN/CORE-END/INJ-ANCHOR/预登记/反证条件/static_assert/RADIUS_PROBE/v2596` 所在 run **一律不删**；
* 被删文本**全文归档**到 `build/us4fast/RADIUS_COMMENTS_ARCHIVE.md`（带删前行号），信息不丢；
  且这些注释在**冻结的父包**里逐字仍在。

---

## 8. 已知风险 / 待办

1. **真机未跑**：编译与 A/B 都要在 910B3 / 判题机上做。本包一切性能结论 `[UNVERIFIED]`。
2. **探针槽位变了**：旧薄路径的 `RadiusProbeHook(30/31/32/33/34)` 中 `31/32/33/34` 随旧代码一起删掉，
   新路径用 `30`（表直接兑现）、`35`（落厚路径）、`36`（表说能跑但 `RadiusSmallDirect` 自己拒了；
   **正常应恒为 0**，非零即 host 闸与 kernel 闸不一致的警报）。凡按旧槽位统计的脚本要改。
3. **tiling 大小变了**（48 → 568 B）：`REGISTER_TILING_DEFAULT(RadiusTilingData)` 在 kernel L6053，
   框架按 `sizeof` 申请，无需额外改动；但**若平台有 tiling 上限**（本项目未见过），这是第一个要看的地方。
4. **`thinRec` 只覆盖 64 核**：`blockDim > 64` 一律不发（`block_dim <= 64` 在 host 闸里）。
5. `GatherMask` 输出写进 `cS[(q0+t)*kk8]`（`kk8 ≤ 64` 而 `rsvdCnt` 可 ≫ 64）这个**历史疑点未动**，
   与本包无关，不碰。
---

## 9. 真机记录（HiDevLab 910B3 · CANN 9.2.1 · 48 AIV）—— 2026-12-06

> 这一节是**唯一**有真机读数的部分；§5 的 −0.20 µs 仍然 `[UNVERIFIED]`（见 §9.4）。
> 设备：`python -B build\devlab9502.py ping` → `{"ok": true, "host": "fbf90611bd43"}`；
> 每个变体都在 `/workspace/run_9502/` 下 `build.sh <src> <tag>`（msopgen aclnn，`SOC=ai_core-ascend910b3`，
> 装到 `inst/<tag>/install`），再用 `run_us4.sh <tag> <reps>` 只跑 c1/c7/c2/c8。

### 9.1 编译 + 安装 PASS

| 项 | 值 |
|---|---|
| 上传的 4 个文件 md5 | kernel `a9eb69c33319c72764e08f0f86e499f5` / tiling `28ddfd862c53c09e7c8a28b2a1169fdf` / key `afada4ae46bf3485043760dd0bd40bde` / host `eafbc7aca74284818198732620af95fa` |
| 设备侧回落 md5 | 与上表**逐字相同**（`build_v2596us4.progress`） |
| `gen rc` / `BUILD_RC` / `INSTALL_RC` | `0` / `0` / `0`，耗时 40 s（03:55:27 → 03:56:07） |
| 产物 | `custom_opp_openEuler_aarch64.run` 1 212 117 B |

⇒ `RadiusTilingData` 从 48 B 涨到 568 B **不影响**真机编译/安装/加载。§8 第 3 条那条风险的
"框架按 `sizeof` 申请" 已被证实（`GetTilingData<T>()` 的实现是
`if (tiling_data->GetCapacity() < sizeof(T)) return nullptr;`，设备侧头文件
`cann-9.2.1/.../exe_graph/runtime/tiling_context.h` L395 逐字确认）。

### 9.2 语义：与父包逐格相同

`reps=40` 与 `reps=6` 两轮，四格每次都是：

| 格 | 本包 | 父包 `v2571-yub` |
|---|---|---|
| c1 | `verify=PASS mismatches=0/4800` | 同 |
| c7 | `verify=PASS mismatches=0/4800` | 同 |
| c2 | `verify=FAIL mismatches=4156/10240` | **同一个数**（harness/golden 既有问题，非回归） |
| c8 | `verify=PASS mismatches=0/10240` | 同 |

`workspace_bytes = 0`、`nb_x/nb_y` 正确，四格全对。

### 9.3 机制证明：薄路径**真的在跑，而且真的兑现**（本节是重点）

**光看"语义没变"证明不了任何事**——`RadiusSmallDirect` 返回 `false` 时父包会**自动退回厚路径**，
输出照样正确。所以必须证明"薄路径自己写完了"。做了三个变体（都只改 `build/us4fast/` 下的临时副本）：

1. **入口探针（`neg2`）**：在 `if (tCode == 1u) {` 顶上插一行把 `out[0]` 写坏 + `return`。
   结果 **c1 4800/4800、c7 4800/4800、c8 10240/10240 全错，c2 保持 4156 不变**
   ⇒ ① `tOn == true`（元字 bit31 真的到了 kernel，§8 第 3 条的担心排除）；
   ② 所有核的 `tCode == 1`（host 闸生效）；
   ③ **c2 一个核都没进**（`bx > 1` 不发表，与设计一字不差）。
2. **去掉退路（`neg6`，决定性）**：`if (hit) {...}` 之后直接 `return`，**不让它退回厚路径**。
   结果 **c1 0/4800、c7 0/4800、c8 0/10240，c2 仍 4156**
   ⇒ 薄路径**自己**把每一格、每一个核的全部槽位写对了（任何一个核没写都会留下未写槽 ⇒ 大面积失配）。
   **这就是 P1 兑现的直接证据**，也是 `hit == true`（探针 36 恒为 0）的直接证据。
3. **负对照走了两个弯路，全部记下来**（都不影响上面两条的结论）：
   - 第一版把 `fa.r` 改成 `1000.0f`：**无效**。原因是薄路径的距离判据读的是 **`a.r2`**（L2767 / L2798
     的 `CompareScalar(..., a.r2, CMPMODE::LE, ...)`），`a.r` **只有闸在用**（`!(a.r > 0.0f)`）⇒ 改它本来就该无效。
   - 第二版把 `fa.r2` 改成 `0.0f`：**也基本无效**（c1/c7 仍然 0 失配）。原因是判题 µs 四格的 fixture 是
     **0.5 格点 + `r = 0.1`** ⇒ 任何两个不同点之间最近距离 0.5 > 0.1 ⇒ **根本没有非自身命中**，
     `r2 = 0.01` 与 `r2 = 0` 的输出**逐位相同**（球内只有自己）。
     ⇒ 在判题形状上，"改半径"这类负对照**天生无效**，别再用它验证薄路径；
     要验就用 1 号/2 号那种"改控制流"的探针。
     （c8 在 `r2=0` 下出现 84/10240 失配，是这个退化现象在 fp16 舍入边界上的残留，同样不解锁"兑现/不兑现"。）

### 9.4 A/B 计时：**不可判定**，不报收益

同机同包、每轮 `reps=40` 的逐格中位数（µs）：

| 轮次 | 包 | c1 | c7 | c2 | c8 |
|---|---|---|---|---|---|
| 1 | A `v2571-yub` | 15.700 | 28.060 | 26.440 | 26.920 |
| 1 | B `v2596-us4fast` | 25.040 | 23.500 | 30.560 | 25.120 |
| 2 | A | 14.140 | 24.160 | 26.780 | 19.760 |
| 2 | B | 14.620 | 27.020 | 16.380 | 15.860 |

- **同包跨轮极差**：A 1.56 / 3.90 / 0.34 / 7.16 µs，B 10.42 / 3.52 / 14.18 / 9.26 µs。
- 预期效应 **0.20 µs** ⇒ 噪声比效应大 **20–70 倍**。这台机器是共享/有竞争的，且
  **绝对读数（14–30 µs）本身就远高于判题机的 6.7–7.2 µs**（harness 含 aclnn/launch 开销）
  ⇒ 它既不能定量也不能定性判 A/B。
- **结论：本包不主张任何提速。** §5 的 −0.20 µs 保持 `[UNVERIFIED]`，发炮决策必须由判题机读数做，
  不能被我这里的数字支撑，也不能被它否决。
