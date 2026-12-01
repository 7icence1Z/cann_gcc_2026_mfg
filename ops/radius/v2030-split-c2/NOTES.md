# v2030-split-c2 —— 编译期 `tiling_key` 隔离 + c2 快路解锁

**sid**：`未发`（本包从未提交平台；读数一律 `[UNVERIFIED]`）

**血统**：`ops/radius/v2029-clean-record`（8/8 Pass，均分 **37.32**，`c1=7.310 / c7=7.800`，
逐格 `c2=6.707 / c3=77.606 / c4=449.291 / c5=201.921 / c6=259.163 / c8=7.040`，**无 `SetScheduleMode(1)`**）。

| 文件 | 父包 md5 | 本包 md5 |
|---|---|---|
| `op_host/radius.cpp` | `cbb9cd7aebdae48de2c8734b9871209d` | `7183ffb1ed4a…` |
| `op_kernel/radius.cpp` | `592cdbc31109839a7620b72bdb057aa3` | `ce7561f76646…` |
| `op_kernel/radius_tiling.h` | （未改，逐字节同父包，1562 B，结构体无新字段） | `1036a1500402…` |
| `op_kernel/tiling_key_radius.h` | 重写（1146 B ⇒ 3430 B） | `afada4ae46bf…` |

> 注：`_tiling.h` 的结构体**不加** `USE_CSR` 字段 —— 它是编译期轴（走 tiling key），
> 不是运行期参数；加字段会破坏"4 文件/零 workspace/无版本漂移"的体例。

---

## 0. 为什么是这两件事（一个包两个变量，逐条论证不可拆）

用户指令：在**不改**任何既有包、**不动**冻结区的前提下，做**两个正交、低风险、体积友好**的改动。
两者拼在同一个 TU 里但**互不共享任何一行**：

| | 改动 | 触及文件 | 触及的编译期实例 |
|---|---|---|---|
| 1 | `tiling_key` 加第三轴 `USE_CSR` ⇒ 按格裁剪热函数 | `tiling_key_radius.h`、`op_host/radius.cpp:67-103`、`op_kernel/radius.cpp:4160/4197-4250/4344-4351/4982/5050/5102/5238` | `radius<DT_X, SMALL_US, USE_CSR>` 的**6 个合法 key** |
| 2 | `RadiusSmallDirect` 进臂闸 `bx==1` ⇒ `bx==1 ∨ (by==1 ∧ px[0]==0)` | `op_kernel/radius.cpp:2894`（闸）＋ `:5347-5355`（入口 `fastOK`） | 与 1 无关（同一实例内运行期分支） |

**不能拆成两炮的理由（AGENTS §"一个变体只改一件事"的例外论证）**：
1. 改动 2 单独发，**增益上限 ≈0**：它只值 c2 一格（预登记"大兑现 ≤6.05"），而 c2 的漂移是**窗口计**
   （同码可漂 +18%，AGENTS §0.6 第 6 条）⇒ 单发测不出、也挡不住"读数在窗口里"的误判。带上改动 1
   的 `c1/c3/c7` 读数（同一次提交同时给 6 个读数）才能**把窗口效应与机制兑现在同一次读数里分开**
   （c1/c7 是 `SMALL_US=1` 格、改动 2 碰不到，正好当窗口对照）。
2. 改动 1 单独发是**纯编译期**改动 ⇒ 预期逐格读数**全在 ±0.15 µs / ±0.3% 内**，单发没有任何可判别的信号，
   而它正是**为改动 2 买的保险**：把 CSR 臂从 µs 四格所在实例里裁掉，才让 `RadiusSmallDirect` 的新闸
   不跟 5000 行冷代码挤同一个 inline 预算（见 §1 的 c3 证据）。
3. 两处都**不含**新 API、不改 UB 布局、不改任何数值路径 ⇒ 失败面互不重叠，可以各自单独回滚
   （回滚点见 §6）。

**为什么不是已封方向**：§0.5 已闭的是"造表向量化 / blockDim / 屏障 / 依赖深度 / 写端攒批 / FMA /
fp16 打包 / 块级 AABB / 一维 F2 桶 / 标量 qgrid"。本包碰的是**编译期模板实例裁剪**（`_closed` 里
一条都没有 —— 唯一沾边的是 `v385-onekey`「单枚举编译 −0.70 分」，那是**把别的 key 也砍掉**
导致 c4/c5 掉进标量链；本包**每个 key 都还在**，只是让"某个 key 用不到的臂"不参与那个实例的优化），
以及**已有快路的适用范围放宽**（`v2022` 那发 `prec=0.81875` 的 WA 来自**已被删除的 `multiB`
自造环形序臂**，不是这条闸，见 §3）。

---

## 1. 改动 1：`USE_CSR` 第三轴（编译期隔离）

### 1.1 证据链（为什么值得动这一刀）

- `v2029` 的 `c3` 走 `RadiusTile4Scan`，与 `v2023-csr-turbo` **同一份函数体**，读数却是
  **69.7 µs ⇒ 77.6 µs（+7.9 µs，+11%）**；而 `c4/c5` 只动了 ±0.4%。
- `SMALL_US=0` 那一个实例里同时装着 `RadiusGlobalCSR` + `RadiusQueryCells` + `RadiusUbDirect`
  + `RadiusTile4Scan` + `RadiusGridScan` ≈ **5000 行**；CCE 的 inline 预算按**实例**算 ⇒
  `RadiusTile4Scan` 从"被内联进 `Process()` 的叶子"退化成"带栈帧的独立符号"，
  每核点名 `⌈npt/512⌉` 次 ⇒ 每次多一次 call/ret + 栈帧读写，`c3` 的 40 核全在热路上。
- 判题机上 `bn(ms)=40`、`c4/c5` 是 `CELLS=40/GRID=0`（`40 核全走 cells 臂 return`）⇒
  `RadiusGlobalCSR` 对它们**零贡献**，却和它们挤同一个实例。
- 真机先例：`refs/others/code/op_kernel/tiling_key_linalg_pinv.h` 用 **10 个** `ASCENDC_TPL_BOOL_DECL`
  做过同一件事（多布尔轴 + 每个 key 显式覆盖）⇒ 这不是我们的发明。

### 1.2 实现（逐处）

- `op_kernel/tiling_key_radius.h`：`ASCENDC_TPL_DATATYPE_DECL(DT_X, C_DT_FLOAT, C_DT_FLOAT16)`、
  `ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1)`、**新增** `ASCENDC_TPL_BOOL_DECL(USE_CSR, 0, 1)`；
  `ASCENDC_TPL_SEL` 显式列**恰好 6 个合法 key**：
  `(SMALL_US=1,USE_CSR=0)`×{fp32,fp16}、`(0,0)`×{fp32,fp16}、`(0,1)`×{fp32,fp16}。
  **永不生成 `(1,1)`**（µs 四格没有 CSR 臂，生成了就是死键）。AGENTS §4(a)：host 能选的每个 key
  都必须在 `SEL` 里，否则"只为某几个 key 设类型 ⇒ 编译报错"（本包不设类型，但同一条覆盖律照守）。
- `op_host/radius.cpp:94-100`：`csr_shaped` **逐条镜像** `RadiusGlobalCSR` 的静态入场门
  （`bx<=1 ∧ by<=1 ∧ d∈{2,3} ∧ AIV==40 ∧ n∈[4096,16M] ∧ m∈[1024,131072] ∧ k∈[32,2048] ∧ k%8==0 ∧ r>0 ∧ r² 有限`），
  `USE_CSR = csr_shaped ? 1 : 0`，`:103` 传 `ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US, USE_CSR)`。
  ⇒ `c4/c5 → 1`；`c3`（fp16 D=2）与 `c6`（`n<8192 ∧ k%8≠0`）→ **0**（`c6` 被 `k&7` 挡、`c3` 被 `SMALL_US`
  挡 —— 与 §0.4 反解出的"唯一剩余排除项 `(a.k & 7) != 0`"一致）。
- `op_kernel/radius.cpp`：`RadiusRunRange<DD,FP16,SMALL_US,USE_CSR>`（`:4160`）里
  `:4197 !SMALL_US && !USE_CSR` 保留 `RadiusUbDirect`（c6 的门）、`:4228/:4250 !USE_CSR` 包住两处
  `RadiusTile4Scan`（fp32/fp16）；CSR 臂只在 `:5102 !SMALL_US && USE_CSR` 下编。
  入口 `radius<DT_X,SMALL_US,USE_CSR>`（`:5238`）。
- 顺手（同文件、零行为）：`RadiusBuildDeintMask` / `RadiusCsrLoadPts` 的 `LocalTensor` 形参
  `按值 → const&`，写侧走 `RadiusMutable`（`:931` 的 `const_cast` 别名，`:937`）。**句柄 40 B/次**，
  但只在冷路径调用 ⇒ 预期收益 ≈0，**只为减实例体积**（inline 预算的直接变量）。

### 1.3 预期与反证

- 预期：`c3` **≤ 72 µs**（拿回 `v2023` 的 69.7 附近）；`c4/c5` 不动（±0.3%）；`c1/c2/c7/c8` 不动（同一实例）。
- 预登记反证条件：**`c3 > 75 µs` 或 `c4/c5` 任一 > +2%** ⇒ 机制不成立，回滚改动 1（§6）。
- 体积：`tiling_key_radius.h` +2284 B、host +3438 B、kernel +8 KB 注释 ⇒ 4 文件 **384 203 B**（预算 394 240 B，余 10 KB）。

---

## 2. 改动 2：c2 快路解锁（`uniWin`）

### 2.1 变量点

- `op_kernel/radius.cpp:2894`：`RadiusSmallDirect` 的第一道合取闸
  `!((!a.seg) || (a.bx == 1) || uniWin)`，其中
  `const bool uniWin = (a.by == 1) && (a.px != nullptr) && (a.px[0] == 0);`
- `op_kernel/radius.cpp:5347-5355`：入口 `fastOK = (tvBx == 1u || uniWin) && tvSpin == 0u && …`，
  `uniWin = (tvBx > 1u) && (tvBy == 1u) && (reinterpret_cast<__gm__ int64_t*>(ptr_x)[0] == 0)`。

### 2.2 为什么不引入 `v2022` 那个 `prec=0.81875` 的 WA

`by == 1 ∧ px[0] == 0` ⇒ **全部查询都在 batch 0**，点窗恒为 `[0, n)` 的**严格升序单区间**，
`j` 的全序号 = 窗内偏移 + 0 = 题面 L279 的全局号。`v2022` 的 WA 来自**被删除的 `multiB`
自造环形序臂**（跨 batch 拼窗口），本包**没有**那条臂；这道闸只是把"窗口是不是升序单区间"从
"`bx==1` 的充分条件"放宽成"**`by==1 ∧ px[0]==0` 的另一个充分条件**"。`c8`（`bx=1 ∧ by>1`）
本来就靠 `bx==1` 进，两个条件互不包含，取并集 = 严格放宽、**不放宽到任何新形状以外**。

### 2.3 预登记判据（照 `build/us4_v2032/PLAN.md` §5.1，逐字）

- c2 **≤ 6.45** ⇒ 兑现（c2 的缺口来自"多批查询被逐批串行"）；**≤ 6.05** ⇒ 大兑现。
- c2 ∈ **(6.50, 6.90)** ⇒ **闸没开**（机制没错，是入口 `okEnt` 把它挡了）⇒ 不许当成"机制无效"。
- 任一格 WA/RE，或 `c1/c7/c8` 任一 > +0.15 ⇒ **立即回滚**（`c1/c7` 是窗口对照）。

### 2.4 入口闸的**已知窄口**（真机覆盖，本地编不进来）

`fastOK` 成立后还要过 `okEnt`：`k%8!=0` 时端点按 `qa∈{2,4,8}` **外扩**，并卡
`(ze & 7)==0 ∧ maxNq*kpad0 ≤ 1024`（`maxNq = ⌈m/bn⌉ + qa`）。`c2` 的 `m` **未测**（AGENTS §0.3 ④）
⇒ 若 `m` 大到 `maxNq*kpad0 > 1024`，整块 fail-closed 回落 `Process()`（行为 = 父包，**不会错**）。
这正是 §2.3 里"反证区间 = 闸没开"的那一档。

---

## 3. 本地门禁读数（逐条真跑，`[LOCAL]` 只证语义）

| 门 | 命令 | 结果 |
|---|---|---|
| 差分自检 | `python -B build/_prefire_check.py ops/radius/v2030-split-c2 --parent=ops/radius/v2029-clean-record` | `[OK] 0 err / 0 warn` → **PASS（可发）** |
| host 语法 | `python -B build/hostwin/host_syntax_check.py v2030-split-c2` | **HOST SYNTAX PASS**（`unused DT_X/USE_CSR/spin/context` 警告 = 父包同款） |
| 向量套件 | `python -B build/_suite_vec.py v2030-split-c2` | **29/29 PASS** |
| cells 套件 | `python -B build/_suite_cells.py v2030-split-c2` | **8/8 PASS** |
| seg 套件 | `python -B build/_suite_seg.py v2030-split-c2` | **13/13 PASS** |
| 判题拓扑 | `python -B build/v1032_pc.py v2030-split-c2 40` | **8/8 PASS** |
| **本包新增** | `python -B build/v2030_split_c2/test_c2_by1.py` | **PASS**（17 用例 × `bn∈{8,40}`，A≡B、A≡C 逐 token 全等） |

### 3.1 新增专项对拍（`build/v2030_split_c2/`）

`_suite_*` / `v1032_pc` 全部只调 `RadiusRunRange<DD,FP16>` 的**默认实例**，而冻结区的
`build/research/2dtile/drv.cpp` **从不调** `RadiusSmallDirect` ⇒ 本包两处改动在既有门禁里
**零覆盖**。新增驱动 `drv2030.cpp`（方括号 argv 多一个 `mode`）+ `test_c2_by1.py`：

| mode | 入口 |
|---|---|
| 0 | `RadiusRunRange<DD,FP16>`（父包默认实例，全臂）—— **A 列** |
| 1 | 复刻入口快路：`RadiusSmallDirect<DD,FP16>(fa,q0,q1,0,ze,0,ze,true)`，decline 则回落 mode 0 —— **B 列** |
| 2 | `RadiusRunRange<DD,FP16,false,true>`（`USE_CSR=1`：无 Tile4Scan / 无 UbDirect）—— **C 列** |

判据：① A≡B 逐 token；② 正向 `hit>0`；③ 负向 `hit==0`；④ A≡C（**裁臂不改语义**）；
⑤ 正向 `fb==0`（每核都兑现，AGENTS §20"全部核 ok=1"）。

关键读数（`bn=40`，判题 ms 拓扑）：

| 用例 | 形状 | hit | fb | skip | A≡B | A≡C |
|---|---|---|---|---|---|---|
| `pos-bx2-d2-k32` | `n=1024,m=64,k=32,bx=2,by=1` | 40 | 0 | 0 | OK | OK |
| `pos-bx2-d2-k25` | 同上但 `k=25`（`k%8≠0`，`qa=8`） | 8 | 0 | 32 | OK | OK |
| `pos-bx2-d2-k31` | `m=80,k=31` | 10 | 0 | 30 | OK | OK |
| `pos-bx4-d2-k16` | `n=2048,m=128,bx=4` | 40 | 0 | 0 | OK | OK |
| `pos-bx2-d3-k40` | D=3 | 40 | 0 | 0 | OK | OK |
| `pos-bx4-d2-f16-k24` | fp16 实例 | 40 | 0 | 0 | OK | OK |
| `neg-px0-8` / `neg-px0-64` | `px[0]≠0` | **0** | — | — | OK | OK |
| `neg-bx2-by2` / `neg-bx4-by3` | `by>1` | **0** | — | — | OK | OK |
| `reg-bx1-by2` | c8 画像 `bx=1,by=2` | 8 | 0 | 32 | OK | OK |
| `csr-c6like-d2-k56` | A 列走 `UbDirect` | — | — | — | — | **OK** |
| `csr-c4like-d3-k64` | A 列走 `Tile4Scan` | — | — | — | — | **OK** |
| `csr-c5like-d3-f16-k64` | 同上 fp16 | — | — | — | — | **OK** |

> `skip>0` 是**设计使然**：`k%8≠0` 时端点按 `qa` 外扩 ⇒ `bn=40` 下每 5 核只留 1 个"组长"写
> 8 行、其余 4 核 `q0==q1` 直接 `return`（引理 1 的无缝覆盖）。`hit + skip == 40 ∧ fb == 0`
> 就是"每核都 ok"。

**⚠️ 驱动的一个忠实性说明**：`drv2030.cpp` 的缓冲区**必须 64 B 对齐**——`RadiusSmallDirect`
L2940/L2952 的两道闸读**真实地址**，`std::vector` 只保证 8/16 B ⇒ 不对齐会让它**永远 decline**、
`hit` 恒 0、"A≡B"变成零证据（本脚本第一版就踩了这一下，已在驱动里写死 `alignas` 式对齐并注明）。

---

## 4. 体积 / 格式 / 红线自检

- 4 文件合计 **384 203 B**（预算 394 240 B，余 **10 037 B**）；`CRLF = 0`（4 个文件逐个核过）。
- `(float)(<无符号表达式>)` = **0**（`(float)(i+1)` 等 4 处是 `int64_t`，AGENTS §4 第 7 条只管无符号）。
- `workspace` **= 0**（host `GetWorkspaceSizes(1)[0] = 0` 未动；kernel 端 3 处只是注释/形参名）。
- 未新增头文件（4 文件上传面不变）；无 `PRINTF` / `getenv`。
- 冻结区**一个字节都没改**（父包 4 文件 md5 见上表首行；未跑任何 git 写命令）。

---

## 5. 本地覆盖缺口（**必须随包上报，不许隐瞒**）

1. **入口 `radius()` 本体本地编不进来**（`[CORE-END]` 之后 + shim 无 `GetBlockNum`）⇒
   改动 2 的 `fastOK/univWin` 与改动 1 的 `TilingKey` 三路分派、`Process()` 的 CSR 分派
   **只有真机覆盖**。本包用 `mode 1` 的**手工复刻**做语义对拍（`:5347-5392` 逐行对齐），
   但"宏拼出来的 key 真的落到 `USE_CSR=1` 实例"这件事**本地无法验证**。
2. **`USE_CSR=1` 只在 `AIV==40` 时被 host 选中**（`v1032_pc.py` 的 `bn=40` 只模拟分区，不模拟 host 的
   `num_cores_aiv`）⇒ 本包对 `USE_CSR` 的覆盖 = `mode 2` 的**直接实例化**，不是"host 真的这么选了"。
   devlab 910B2 = **48 AIV** ⇒ 那台机器上 `USE_CSR` 自动为 0，**测不出改动 1**。
3. **`c2` 的 `m` 未测**（AGENTS §0.3 ④）⇒ §2.4 的 `maxNq*kpad0 ≤ 1024` 是否成立，只能由判题读数反证。
4. `_suite_seg.py` 的 seg 支是逐查询标量链（A/B 同码）⇒ 它的 13/13 对新增分支是**同义反复**，只起回归钉住作用
   （与父包同款限制，已在此登记）。
5. `host_syntax_check.py` 打印的「`!! 开关行没找到，B 态检查跳过`」是**父包已有的行为**
   （在 `v2029-clean-record` 上逐字同输出），不是本包引入。

---

## 6. 回滚点（单变量可回滚）

- 回滚改动 1：`tiling_key_radius.h` 删 `USE_CSR` 轴 + `SEL` 第三块；host 删 `:67-101`；
  kernel 把 `USE_CSR` 模板形参留成默认 `false`（三处 `if constexpr` 自然退化成父包）。
- 回滚改动 2：`:2894` 去掉 `|| uniWin`（`uniWin` 局部变量可留，编译器会警告）；
  `:5347-5349` 把 `fastOK` 的 `tvBx == 1u || uniWin` 还原成 `tvBx == 1u`。
- 两者互不依赖 ⇒ 可只回滚一个。
