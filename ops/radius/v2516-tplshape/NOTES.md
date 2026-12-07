# v2516-tplshape —— 每块消掉一次 GM 往返（编译期形状特化）

> **血统**：`ops/radius/v2474-t4tab`（整目录复制后改），父包 `op_kernel/radius.cpp` md5
> `32694787DEB8CAA92C9D4A453742E316`、341346 B / 6112 行。
> **本包状态**：未发。**未发炮、未提交**（发炮由仓库主人执行；本包不含 sid）。
> **本地门禁**：见 §7（`pack_gate` 8/9 项 OK，A1 与父包同样 FAIL；34/34、102/102、bn=19/20 全 PASS）。
> **证据分级**：所有耗时数字都是**判题机历史读数**或**成本模型推算**，本机没有 NPU/CANN
> ⇒ 本包**没有任何一条实测性能数字**，收益一律 `[UNVERIFIED]`。

---

## 1. 唯一变量（具体到文件与行）

一句话：**新增 tiling key 第 4 轴 `SPH`，把 x 的 DMA 长度所依赖的 `(n, D)` 冻结成编译期常量，
于是 x 的 GM→UB DMA 可以提到 tiling 读取**之前**发，两次串行 GM 往返合成一次。**

| 文件 | 改动 | 行 |
|---|---|---|
| `op_kernel/tiling_key_radius.h` | 新轴 `SPH`（UINT，3 值），SEL 从 3 块/6 键 → 3 块/10 键 | 全文 |
| `op_kernel/radius.cpp` | 文件作用域常量 `RSP_XN/RSP_RAW_OFF/RSP_RAWH_OFF` + UB 预算 `static_assert` | L2316-2320 |
| 同上 | `RadiusSmallDirect` 加模板参 `int PS = 0`（L2321）、函数参 `bool preX = false`（L2324） | L2321/L2324 |
| 同上 | `PS != 0` 时 fail-closed 形状复核（`return false` 退回厚路径） | L2325-2332 |
| 同上 | UB 落点单一真源：`oRAW0/oRAWH0` + 两条 `static_assert` 与文件作用域常量对齐 | L2411-2418 |
| 同上 | x 的 DMA 外包一层 `if (xNeed)`（`PS != 0` 时 `xNeed = !preX`） | L2472-2492 |
| 同上 | `radius()` 加模板参 `uint32_t SPH`（L5946）；`xPre` 标量判 32 B 对齐（L5983） | L5935-5983 |
| 同上 | **预载**：tiling 的 `DataCopyPad` 之后、`SetFlag<MTE2_S>` 之前发 x 的 `DataCopy` | L5997-6024 |
| 同上 | 三处调用点按 `SPH` 展开成 `RadiusSmallDirect<DD, FH, PS>` 并传 `xPre` | L6155-6173 |
| `op_host/radius.cpp` | `sph_shaped` 判定（逐条镜像 kernel `fastOK`，另加 `m<=320` 的自有上界）+ `SPH` 推导 + 4 参 `ASCENDC_TPL_SEL_PARAM` | L114-147 |

**净增 12568 B（4 个源码 369139 → 381707 B）**，其中绝大部分是注释。`op_kernel/radius.cpp`
349056 B / 6204 行、`op_host/radius.cpp` 25108 B / 336 行、`tiling_key_radius.h` 5073 B / 75 行。

---

## 2. 第一步（前提）已在本机证过：确实是**两次串行** GM 往返

用户要求"先证前提，前提错了就停"。证据如下（全部本机 `read` 核对）：

| 序 | 事件 | 位置（父包行号） | 依赖的 tiling 字段 |
|---|---|---|---|
| ① | tiling 48 B `DataCopyPad` | `radius.cpp` L5944 | 无（长度 = `sizeof(RadiusTilingData)`） |
| ② | `SetFlag/WaitFlag<MTE2_S>` ← **第 1 道等待** | L5945-5946 | — |
| ③ | 12 次 `tilUb.GetValue()` 取标量 | L5947-5962 | — |
| ④ | 入口闸 `fastOK` / `q0,q1` / `kAli` 门 | L5995-6049 | **n, m, k, d, bx, by, r, r2, spin, out/x 指针值** |
| ⑤ | x 的 GM→UB `DataCopy` | **L2452（fp16）/ L2457（fp32）** | **只有 `n` 与模板 `DD`**：`nfh=((n*DD)+15)&~15`、`nf8=((n*DD)+7)&~7` |
| ⑥ | `SetFlag/WaitFlag<MTE2_V>` ← **第 2 道等待** | **L2518-2519** | — |

⇒ ⑤ 的长度只依赖 `n` 与 `DD`，而 `DD` 在 L6071-6075 由**运行时** `tvD` 选出，`n` 由 ③ 从 tiling 读
⇒ ⑤ 在结构上只能排在 ② 之后 ⇒ **两道 GM 往返串行**。前提成立（所以没有停，继续建包）。

**同一张表也是本包"只冻 `n` 和 `D`"的依据**：`m` 只进 `q0/q1`（DMA 之后才算）、`k` 只进
`kk8/al/qa`、`bx/by` 只进 `seg`/入口闸，它们都**不改变 x DMA 的长度或落点**。
少冻一个量就少一处"编译期形状 ≠ 运行时 tiling"的静默面。

---

## 3. 轴设计（`SPH`）

`SPH = 0` 不冻结（原样回退）｜`SPH = 1` = `(n=2048, D=3)`｜`SPH = 2` = `(n=2048, D=2)`。
`dtype` 走已有轴 `DT_X`，不重复编码。

### 3.1 键覆盖表（host 能选到的每一个 key）

| # | `DT_X` | `SMALL_US` | `USE_CSR` | `SPH` | 谁走它 | 冻结的形状 |
|---|---|---|---|---|---|---|
| 1 | FLOAT | 1 | 0 | 0 | µs 格但形状不在冻结档（**c2** 及一切 `n≠2048`） | — |
| 2 | FLOAT | 1 | 0 | 1 | **c1**（`m=75,n=2048,D=3,k=32,bx=1,by=1`） | n=2048, D=3 |
| 3 | FLOAT | 1 | 0 | 2 | µs 且 `D=2`（c2 不进来，见 §4；留着给 `bx==1 ∧ n=2048 ∧ D=2` 的形状） | n=2048, D=2 |
| 4 | FLOAT16 | 1 | 0 | 0 | fp16 µs 但形状不在冻结档 | — |
| 5 | FLOAT16 | 1 | 0 | 1 | **c7**（c1 的 fp16 孪生） | n=2048, D=3 |
| 6 | FLOAT16 | 1 | 0 | 2 | **c8**（`bx=1,by>1`,fp16），**当且仅当它的 `n==2048`** | n=2048, D=2 |
| 7 | FLOAT | 0 | 0 | 0 | ms 且进不了 CSR（c3/c6 这一族） | — |
| 8 | FLOAT16 | 0 | 0 | 0 | 同上 fp16 | — |
| 9 | FLOAT | 0 | 1 | 0 | ms 且能进 CSR（c4/c5 这一族） | — |
| 10 | FLOAT16 | 0 | 1 | 0 | 同上 fp16 | — |

* `SMALL_US=1 ∧ USE_CSR=1` 仍然**不生成**（语义上不可能，host 永不选）。
* ms 两支只给 `SPH=0`：ms 走 `SMALL_US=0`，薄路径被 `if constexpr` 整块裁掉，`SPH` 在那里**没有消费者**
  ⇒ 给 ms 生成 `SPH≠0` 只会凭空多编 4 个 ~5000 行的键（编译时间税），收益恒 0。
* 覆盖恰好 10 键，无悬空键（`build/tplshape/check.py` §② 静态数出来是 10）。
* `sph_shaped` 里除了 fastOK 的镜像，还钉了一条**本包自有的更紧上界 `m <= 320`**：
  `RadiusSmallDirect` 的入口闸还有两条 host 看不见的门（新包 L2369/L2371）——
  `kk8 == kk` 时要求 `nq <= 16` 且 `nq*kk8 <= 1024`。判题机 µs 四格 `blockDim = min(40, m)` 再钳到 20
  ⇒ `cap == 20` ⇒ `nq = ceil(m/20)` ⇒ **`m <= 320` ⟺ `nq <= 16`**，且 `nq*kk8 <= 16×64 = 1024` 自动成立。
  `m > 320` 时薄路径会自己退回厚路径，那次预载纯属白跑 ⇒ 宁可 `SPH=0`（回到父包行为）。
  c1 的 `m = 75` 稳稳在界内；**c8 的 `m` 未知（> 20 且没测出来）⇒ 若它 `m > 320`，本包对 c8 收益 0
  但也不亏**（这是"未知形状参数不许假设"那条纪律在 host 侧的落地）。

### 3.2 一处**故意偏离**用户第 3 步（要写清楚）

用户第 3 步说"`SPH≠0` 时 kernel 不再从 tiling 读 `n/m/k/d/bx/by/isFp16`，只读 `r/r2`"。
本包**没有那样做**：`SPH≠0` 仍然照旧读那 48 B 一次（字段、偏移、`GetValue` 次数全不变）。

为什么：那条要求的手段是"少读几个字段"，目的是"少一次等待"。而**等待的次数由 DMA 的道数决定，
不由 `GetValue` 的个数决定** —— 少读 10 个标量只省 `10×7.4 ≈ 74 cycle`，把 x 的 DMA 提前才省
`≈1239 cycle`。反过来说，若按字面把 `n/m/k/d/bx/by` 全部冻进 key，`SPH` 会变成 2(dtype)×形状档
的笛卡尔积，`m` 的每一档都要一个键，而 `m(c2/c8)` **是全仓唯一没测出来的形状参数**（AGENTS §0.3 ④）
⇒ 那样做必然要把一个未知量写死，正是本任务明令禁止的。所以：**只冻 x DMA 真正需要的 `(n,D)`，
其余照读**；目的（每块一次往返）达成，且没有引入对 `m` 的假设。

### 3.3 `r` / `r2` 的处理（用户第 4 步的 A/B 两算）

前提是"`SPH≠0` 时根本不读 tiling"，那样 `r`/`r2` 只能另找来源：

* **方案 A**：`r`/`r2` 留在 48 B tiling 里，与 `x` 的 DMA **并发**发、共用同一次等待 ⇒ **0 cycle 额外**
  （只多一个 8 B 段的读，长度已经是 32 B 的整数倍，没有额外 DMA 头）。
* **方案 B**：`GetValue` 式标量 GM 读（`__gm__ float*` 直接读）⇒ `2 × 73 = 146 cycle`，
  且这 146 cycle 落在**依赖链**上（`tvR > 0` 的闸要用它）。

**A 便宜 146 cycle，B 多一次串行依赖**。而本包实际走的是 A 的加强版：那 48 B 一次读完，
`r`/`r2` 搭车，**额外成本 = 0**，`r` 仍是运行时值（`tvR > 0` 的门语义不变），字段布局不动
（`sizeof(RadiusTilingData)==48` 的 13 条 `static_assert` 一条没碰）。

---

## 4. ⚠️ 一个**反直觉的发现**：`c2` 根本进不了薄路径，必须排除

`RadiusSmallDirect` 的入口闸（本包 L2358-2362）是
`if (!((!a.seg) || (a.bx == 1) || segA) || n < 64 || n > 2048 || kk <= 0 || kk > 64 || nq <= 0 ||
(!entryFull && ((kk & 7) != 0)) || !(a.r > 0.0f) || !(a.r2 <= 3.402823466e38f) || a.m >= 16777215)
return false;`，而 `seg = (bx > 1)`、`segA` 在 L2355 被写死成 `false`（v2323 实测关闭）
⇒ **`bx > 1` 的格一律 `return false`，落回厚路径 `KernelRadius`**
（`RadiusRunRange` 的通用调用点在 L3542，不是 `radius()` 的快路）。

⇒ c2（`fp32, bx>1, D=2`）**永远不会用上预载**。若 host 不管 `bx` 就选 `SPH≠0`，c2 会白付一次
24 KB 的 x 预载（≈0.7 µs 量级的浪费，且 24 KB 搬完才发现没人要）。
**所以 `sph_shaped` 里钉了 `bx == 1`**。c8（`bx=1 ∧ by>1`）不受影响：入口闸只钉 `bx`，
`by>1` 走的是 `multiB` 支，预载照样生效（前提仍是它的 `n == 2048`，这一点全仓未知）。

**这意味着本包的现实收益面是 c1、c7，以及 c8（若 `n==2048`）；c2 收益恒 0、且必须保持 SPH=0。**

---

## 5. 预期增益（`[UNVERIFIED]`，按成本模型）

| 项 | 值 | 来源 |
|---|---|---|
| 一次 GM 往返（tiling 48 B + 等待）的判题机当量 | **0.687 µs ≈ 1239 cycle** | 提前退出阶梯 `v2511` 3.860 → `v2484` 剪枝后 4.547 → …（`v2513-t0tval` / `v2503-t0c1` 一族，同血统） |
| 本包省下的次数 | **每块 1 次** | 结构论证（§2） |
| ⇒ 每格预期 | **−0.5 ~ −0.7 µs** | 假设 `t_after = t_before − 1239·cycle→µs`，且 x 与 tiling 真的能并发（MTE2 顺序流水，见 §6 把手①） |
| 旧口径警告 | **不是 89 cycle** | 89 = 12 次 UB 标量读的价；tiling 那道等待是 **1239**。用 89 算会低估 14 倍 |
| 不受影响 | c3/c4/c5/c6 | `SMALL_US=0` ⇒ `SPH=0` ⇒ 逐行原样 |

**反证条件（预登记，写死）**：① c1 ≥ 7.00 µs；② `|Δ| ≤ 3%`（即落在噪声里）；
③ 任何 ms 格（c3-c6）慢 > 2%（那说明多出来的 key/TU 体积把别的格拖了，净负）。
任一成立 ⇒ 本机制判负，不许拿"c1 单格好看"救它。

---

## 6. 三条静默失效把手（本包最该被审的地方）

1. **两道 DMA 其实没并发**（收益归零，但**结果仍然对**）。
   `SetFlag/WaitFlag<MTE2_S>` 只保证"此前所有 MTE2 完成"。若某天有人把 y 的 DMA 也挪到 flag 前、
   或某个 API 内部插了 `PipeBarrier`，本包就会退化成"x 早发一点、等待一样长"。
   **辨别**：c1 的 Δ 在 0 附近、c7 同步为 0、而 ms 四格不动 ⇒ 先怀疑这个，别怀疑"机制本身不成立"。
2. **host 的 `SPH` 与 tiling 的 `n/d` 来源不一致**（**会静默算错**）。
   `SPH` 来自 host 自己的 `n`/`d` 推导（`op_host/radius.cpp` L33-39，取自 x 的 shape），
   tiling 里写进 `RadiusTilingData` 的也是同一批变量 —— 目前是同一份，但**它们不是同一个对象**。
   若将来有人只改一处（例如按 `ptr_x` 收窄 `n`、或把 `d` 从 `y` 取），预载长度就会与实际不一致。
   本包的防线是 `RadiusSmallDirect` 里的 `PS` 复核（`a.n != 2048 || DD != PS ⇒ return false`）：
   **形状不符一律退回厚路径，不产生错结果**（代价是那一格变慢，不是变错）。
3. **`SPH` 选出来了但 `tvD`/`DT_X` 与它不符**（**会静默算错**，同 `isFp16` vs `DT_X` 的那一类不变量）。
   例：host 认为 `d=3` 选了 `SPH=1`，tiling 到 kernel 里 `tvD` 却是 2。本包两道防线：
   ① 调用点按 `tvD` 分派，`tvD != SPH` 那一支传 `PS=0`（**不用预载数据**，走父包原路）；
   ② `RadiusSmallDirect` 的 `PS` 复核再挡一次。⇒ 最坏是白搬 24 KB，不是错结果。
   ⚠️ 这两道防线都只在 **`SPH≠0` 的 4 个键**里生效；`SPH=0` 的键不受影响（它压根没预载）。

另外两处**真·静默**风险（本包用编译期断言钉死，不是靠纪律）：
* UB 落点漂移：预载写 `RSP_RAW_OFF=74240`/`RSP_RAWH_OFF=98816`，而 `RadiusSmallDirect` 内部的
  `oRAW0=oIXI+8192`/`oRAWH0=oRAW0+24576` 是**另一条布局链算出来的**。两条 `static_assert`
  （L2415-2416）把"算出来"和"写死"绑在一起，漂移即编译失败。
* 32 B 对齐：`DataCopy` 的 GM 基址要求。没有官方保证 ⇒ L5983 先标量判一次，
  不过就**一条预载都不发**（`xPre=false`），`RadiusSmallDirect` 照父包原位补发。
  `t4probe` 在本机的对齐档下读出 `[ALN] x&63=0 y&63=0`（分配器给的是 64 B 对齐），
  但**判题机的分配器未测** ⇒ 这个标量判断不能省。

---

## 7. 本地门禁（本机无 NPU/CANN，只有语义与静态面）

| 门 | 命令 | 结果 |
|---|---|---|
| 语义 34 用例 | `python -B build/v2202_suite/run_suite.py v2516-tplshape` | **34/34 PASS**（Sort32/MrgSort 单元自检 PASS） |
| 薄路 102 用例 · 判题拓扑 `bn=40` | `python -B build/uslean2/harness_uslean32.py v2516-tplshape --bns=40` | **102/102 PASS**，逐核 `ok=B/B`、薄路 `Σnq==m`、`cov=OK`（4.0 s） |
| 厚路 `bn=19` | `python -B build/uslean2/harness.py v2516-tplshape --bn=19` | 351 用例 / **0 不一致** / 可判 348 / 形状覆盖 **115/115** / 全核接管 234 |
| 厚路 `bn=20` | 同上 `--bn=20` | 同上（**0 不一致**） |
| 对齐探针 | `python -B build/uslean2/t4probe.py v2516-tplshape` | `[ALN] x&63=0 y&63=0`（`align=True` 档） |
| 静态包门 | `python -B tools/pack_gate.py ops/radius/v2516-tplshape --strict-warn` | A2 **372.8/390.0 KB（余 17.2 KB）**、A3 workspace=0、A4/A5/A6/A7 OK；**A1 FAIL 与父包完全相同**（缺 `CMakeLists.txt`/`README.md`，平台自动补） |
| 自检 | `python -B build/tplshape/check.py` | 4 源码 `CRLF=0`、裸 `CR=0`、控制字符 0、`U+FFFD=0`；轴 4 个、键 **10**、`SMALL_US=1∧USE_CSR=1` 未生成 |

### 7.1 ⚠️ 本机门禁**覆盖不到**的四件事（必须先承认）

1. **`radius()` 与 `Process` 不在任何本地门的编译范围里。** `tools/radius_hostsim.py::extract_core`
   只取 `[CORE-BEGIN]`…`[CORE-END]`（L12…L5716），而 `radius()`（L5946 起）在核外 ⇒
   **本包最核心的两段（预载块、调用点按 `SPH` 分派）在本机一次也没被编译过**。
   三道门全绿只证明"核内的 `PS=0` 路径没坏"。
   可编译性依据只有：`ASCENDC_TPL_UINT_DECL/SEL` 逐字抄自同平台真实提交
   （`build/research/eigh-distill/extract/jnu_op-zxfj/eigh/op_kernel/tiling_key_linalg_eigh.h` L20/L26），
   其余是 C++ 模板与 `if constexpr`，无新 API。
2. **`SPH≠0` 的代码路径在本机一次也没跑过**：三道门都进 `RadiusRunRange<DD,FP16>`（`PS` 默认 0），
   没有一条驱动 `radius<DT_X, 1, 0, SPH≠0>` 的用例。⇒ 预载的落点、长度、与 `xNeed` 的配合
   **全部依赖代码审读**。
3. **AICore 编译器语义**（禁 `unsigned↔浮点` 强转、禁 `PRINTF`）本机不检查。本包新增代码里
   唯一的新型强转是 `(uint32_t)(((RSP_XN * SPH_D) + 15u) & ~15u)`（全整数）与
   `((reinterpret_cast<uint64_t>(x) & 31ULL) == 0ULL)`（指针→整型，整数域）⇒ 不触碰那条禁令。
4. **编译时间**：372.8 KiB / 390 KiB，键数 6 → 10。若判题机上出现 `Compile Error` 超时，
   **第一刀砍 `SPH=2`**（−2 键、−1.8 KiB，c8 转 SPH=0 原样回退，c1/c7 的收益不受影响）。

---

## 8. 为什么不选"另一条看起来更便宜"的路（记录在案，未实施）

**把 tiling 的 `DataCopyPad` 换成 12 次 `__gm__` 标量读**：`12 × 73 = 876 cycle < 1239`，
且可以"先读 `n`,`d` 两个（146 cycle）→ 发 x DMA → 其余 10 个在飞行中读完（730 cycle）"⇒
省下的是同一量级（~0.4 µs 而非 0.7 µs），**且不需要新 key 轴、不增 4 个 TU、不碰 UB 布局**。

没选它作为本炮的原因：① 它是**逐格**收益（12 次读在每块都付），而 DMA 合并是**结构**收益；
② 它需要 12 次 GM 标量读的地址计算（每块多 ~36 条串行算术），在 c1（每核 3.75 条查询）上
不一定净赚；③ **它和本包可以叠加**（先合并等待、再把 tiling 读拆成标量读）。
⇒ 建议作为**下一炮的独立探针**（唯一变量：`DataCopyPad` → 12 次 `__gm__` 读 + 重排），
本包不把它塞进来（AGENTS：一个变体只改一件事）。

**另一条已排除的写法**：把 `r`/`r2` 从 tiling 挪到 `GetValue` 标量 GM 读（方案 B，+146 cycle）
—— 只有在"完全不读 tiling"的前提下才有意义，而 §3.2 已经说明本包不追求那个前提。

---

## 9. 一句话总结

**每块两次串行 GM 往返 → 一次。** 代价是 tiling key 从 6 键变 10 键（+12.6 KiB 源码，
+4 个 µs TU）与一条 `bx==1` 的排除；收益面是 c1/c7（+c8 若 `n=2048 ∧ m<=320`），c2 与 ms 四格恒不受影响。
三条静默失效把手都有**编译期或 fail-closed** 的兜底：UB 落点漂移 → 编不过；形状不符 → 退回厚路径；
32 B 不对齐 → 不发预载。

---

## 10. 如果今晚其余十一发全为负，"我凭什么认为这次不一样"

三条，都可被上面的读数检验：

1. **它不是又调一个门参数，而是删掉一次等待。** 此前十一发改的多是"算得快一点 / 少搬一点"，
   而本包动的是**流水结构**：`MTE2` 上的**道数**从 2 降到 1。AGENTS §0.1 对账过：
   µs 四格的地板是 `t0(20) + prep = 6.471`，其中 `t0(20)=5.090` 是**入口地板**，
   而入口里第一件事就是那次串行的 tiling 往返 —— 本包是**第一发直接作用在入口地板上的**，
   不是作用在地板之上的算术里。
2. **它的收益与"命中率/密度/查询条数"全都无关。** 十一发里失败的多数是密度相关
   （稀疏 fixture 上不兑现），本包的 0.69 µs 是**每块固定**的，c1 每核只有 3.75 条查询也照拿。
   ⇒ 它不依赖判题数据的任何性质，只依赖"确实有两道 DMA"（§2 已在本机逐行证实）。
3. **它失败的样子是可分辨的。** 若 c1 Δ≈0 且 c7 同步 0、ms 四格不动 ⇒ 只能是"两道 DMA 没并发"
   （§6 把手①），那就地能定位，不必像前几发那样回到"是窗口还是机制"的猜谜。
   **反过来说：如果连 c1 与 c7 都读不到 −0.5 µs，那"两次 GM 往返"这条前提本身就该被推翻**，
   而它是本包唯一的前提。

## §9 lead 发炮前的一处复核修正（必读）

**`ASCENDC_TPL_UINT_DECL` 第二个参数由 `ASCENDC_TPL_2_BW` 改为字面量 `4`。**

- 依据：`refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu_tiling_key.h`
  **L27–L30** 是 `ASCENDC_TPL_UINT_DECL(schMode, 4, ASCENDC_TPL_UI_LIST, ...)`，
  L46–L48 是 `ASCENDC_TPL_UINT_SEL(schMode, ASCENDC_TPL_UI_LIST, ...)` ——
  **这是本仓唯一一个"真的提交过、真的跑过"的 UINT 轴先例，它用的是字面量 `4`，不是 `ASCENDC_TPL_2_BW`。**
- 全仓 grep `ASCENDC_TPL_2_BW` 只有本包两处（注释 + L50），**没有任何文件用过这个宏名**。
- 本仓第二处 UINT 轴 `ops/radius/v570-scratch-grid/op_kernel/tiling_key_radius.h` L21 也是 `4`。
- ⇒ **改成 `4` 后，这一行与真机先例逐字同形**；`ASCENDC_TPL_UI_LIST` 与 `ASCENDC_TPL_UINT_SEL` 的写法、
  三条 `ASCENDC_TPL_ARGS_SEL` 的分组、键覆盖全部不变。

修正后 `op_kernel/tiling_key_radius.h`：**5 043 B / md5 `25861154be718c03a04f435b30a93f36`**，
CRLF 0、裸 CR 0、控制字符 0、`\ufffd` 0。包内四个源码合计 **381 677 B**。

**⇒ 这是"本地门禁零校验"那一类风险的唯一可做的事：把不可验证的一行，对齐到唯一一个可验证的先例上。**
