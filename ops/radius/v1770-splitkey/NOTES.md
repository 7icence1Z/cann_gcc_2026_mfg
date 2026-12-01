# v1770-splitkey —— tiling key 按 µs / ms 拆成两套物理 kernel 二进制

**状态：`sid：未发`。** 本机无 NPU、无 CANN 工具链 ⇒ 包内所有耗时/收益一律 `[UNVERIFIED]`。

## 1. 血统与唯一变量

* **血统包**：`ops/radius/v1765-c5-1pkt-fast`（整目录复制，未改任何既有包）。
  md5：`op_host/radius.cpp` `0ef3bb2b99f536484b11aaaa63611da5`、`op_kernel/radius.cpp` `ba22e819bf81976da1175260cc9fb2c6`、
  `op_kernel/radius_tiling.h` `1036a15004028cf2b3069319c56a7618`、`op_kernel/tiling_key_radius.h` `617ecda0a215f355f7493123eb2fefc3`、
  `NOTES.md` `e64df3d0bebdfe2e24fd0621d44b21f4`（复制后 `radius_tiling.h` 与 `NOTES.md` 逐字节未动）。
* **唯一变量**：tiling key 从一维（`DT_X`）扩成**二维**（`DT_X` × `SMALL_US`），使 µs 四格（c1/c2/c7/c8，`!wide_axis`）与
  ms 四格（c3/c4/c5/c6，`wide_axis`）各自实例化一份**独立的** `radius<DT_X, SMALL_US>`，并在 µs 档用
  `if constexpr (!SMALL_US)` 把 cells 臂（`RadiusQueryCells` 及其三个被调 `RadiusCellExact` / `RadiusCellRows` / `RadiusCellGroup`）
  **编译期裁掉** ⇒ 两档的机器码彻底分开，以后改 ms 臂不再动 µs 四格的体积 / I-cache。

### 逐文件逐行（全文只有这三处改动）

1. `op_kernel/tiling_key_radius.h`（新内容在 **L16 / L22**）：新增 `ASCENDC_TPL_BOOL_DECL(SMALL_US, 0, 1)`（轴声明）与
   `ASCENDC_TPL_BOOL_SEL(SMALL_US, 0, 1)`（取值），**同一个 `ARGS_SEL` 里两轴各给满值** ⇒ 2 dtype × 2 bool = 4 个 key 全部被覆盖
   （AGENTS §4(a) 末条：只覆盖一部分 key ⇒ 算子 kernel 编译报错）。
2. `op_host/radius.cpp`：
   * L44 的 `ASCENDC_TPL_SEL_PARAM(context, DT_X);` 删除；
   * `wide_axis` 的定义**从 L148（blockDim 分档处）上移到 attr 解析之后**（新 **L64**），因为 `ASCENDC_TPL_SEL_PARAM` 需要 `k`
     而 `k` 在 **L51** 才解析完；
   * 新增 `const uint32_t SMALL_US = wide_axis ? 0u : 1u;`（**L65**）与 `ASCENDC_TPL_SEL_PARAM(context, DT_X, SMALL_US);`（**L66**）；
   * 下游 blockDim 分档（**L161**：`int32_t cap = wide_axis ? block_dim : 20;`）**复用同一个 `wide_axis`**，不新增常量、不改判据 ⇒ 分档逻辑一字未变。
3. `op_kernel/radius.cpp`：
   * `RadiusRunRange`（7 参 **L1886** 与 1 参包装 **L2041**）、`RadiusRunSegs`（**L2048**）、`class KernelRadius`（**L2062**）各加 `bool SMALL_US = false`
     （**默认 `false`** ⇒ 本地 CPU shim / `build/research/2dtile/drv.cpp` 现有的 1 参与 2 参调用 100% 源码兼容）；
   * **L1908–L1913**：`armWorth` 与 `RadiusQueryCells<DD, FP16>` 的调用整块包进 `if constexpr (!SMALL_US) { ... }`；
   * 入口 **L2286**：`template <typename DT_X>` → `template <typename DT_X, bool SMALL_US>`，（**L2298**）`KernelRadius<DT_X, SMALL_US> op;`。

## 2. 真机先例（写法逐字同构，不是发明）

| 用到的东西 | 先例（同平台真实提交物） |
|---|---|
| `ASCENDC_TPL_BOOL_DECL(NAME, 0, 1)` + `ASCENDC_TPL_BOOL_SEL(NAME, 0, 1)` | [`refs/others/code/op_kernel/tiling_key_linalg_pinv.h`](refs/others/code/op_kernel/tiling_key_linalg_pinv.h)：9 个 bool 轴，且 L19 的 `BOOL_SEL(TAIL, 0, 1)` 证明**一个 `ARGS_SEL` 里给两值会生成 2 个 key**（`FACTS.md` L1379 已核） |
| 入口 `template <typename DT, bool B1, bool B2, ...> __global__ __aicore__` | [`refs/others/code/op_kernel/linalg_pinv.cpp`](refs/others/code/op_kernel/linalg_pinv.cpp) L178–179 |
| kernel 体内 `if constexpr (...)` 分发 | 同上，L180 起全程用它 |
| `ASCENDC_TPL_SEL_PARAM` 多参 | [`refs/others/code/op_host/linalg_pinv.cpp`](refs/others/code/op_host/linalg_pinv.cpp) L45–46 与 L315，**10 参**调用 ⇒ 变参宏，本发 2 参安全 |

## 3. 为什么这不是已闭方向，以及为什么现在做

* AGENTS §0.5 闭的是**算法族**（造表向量化 / blockDim / 屏障 / 写端攒批 / 依赖深度 …）。本发**不动任何算法**，
  只改 TilingKey 的**轴**（编译期结构）。语义上它连一行算术都没换。
* 动机来自合包代（v1760–v1765）的实际痛点：ms 臂（cells）与 µs 臂编在**同一份实例**里 ⇒
  ① 以后每次改 ms 臂，µs 四格的二进制跟着重排（体积税 + I-cache 布局都动），µs 四格的读数就**不再可跨发比较**；
  ② 反过来改 µs 也可能把 ms 拖下水。切开以后两条线各自可归因 —— 这是接下来 ms 臂还要连续动的前提条件。
* 为什么不是两个包：平台只认一个算子工程 + 一份 `tiling_key`，"物理两档"只能走 tiling key。
  （`KERNEL_TASK_TYPE_DEFAULT` 那条通道在 Tiling 模板编程下是死门，AGENTS §4(a)；本发**没碰它**。）

## 4. 关键论证：被裁掉的臂在 µs 档里**可证不可达**

cells 臂的进臂判据是

```
armWorth = n*(0.156 - 6.0/128) - 1400 - n*128/m > 0         // 0.156-0.046875 = 0.109125
```

后一项 `n*128/m ≥ 0` 只会让它更难成立，于是 `armWorth > 0 ⇒ n*0.109125 > 1400 ⇒ n > 12829.3`，即 **n ≥ 12830**。
而 µs 档的分档判据 `wide_axis = (n >= 8192) || (m > 0 && m*k >= 65536)` 取 0 ⇒ **n ≤ 8191**。
两者相差 4638 点，**不贴边、不靠常数巧合**。

* ⇒ 8 格上「属于 µs 档 ∧ cells 臂被进过」这个组合**从来不存在**；
* 反向也安全：c6 那类「n 小但 `m*k ≥ 65536`」的形状 `wide_axis = 1` ⇒ `SMALL_US = 0` ⇒ **臂原样保留**；
* 所有**可能**进过 cells 臂的形状（`n ≥ 12830`）都满足 `n ≥ 8192`，必然落在 ms 档。

所以本发在 8 格上的耗时应当**逐格不变**；它的价值是结构性的（§3），不是这 8 格的提速。

## 5. 门禁（本机 2026-11-27 实跑）

| 门 | 命令 | 结果 |
|---|---|---|
| 常设 | `python -B build\_suite_vec.py v1770-splitkey` | **PASS 29/29**（A 标量链 == B 向量臂，逐字节） |
| 常设 | `python -B build\_suite_cells.py v1770-splitkey` | **PASS 8/8** |
| 常设 | `python -B build\_suite_seg.py v1770-splitkey` | **PASS 13/13**（脚本自述：seg 分支 A/B 同码，本跑属同义反复） |
| 常设 | `python -B build\_golden_cmp.py v940-c2vec v1770-splitkey` | **PASS 8/8**（与现行基准包交叉逐字节） |
| 常设 | `python -B build\v1032_pc.py v1770-splitkey 40` | **PASS 8/8**（判题拓扑 bn=40，AGENTS §9-⑳） |
| 常设 | `python -B build\hostwin\host_syntax_check.py v1770-splitkey` | **PASS**（A 默认态；B 探针态在**父包里也同样跳过**——开关行不存在，与本发无关） |
| 常设 | `python -B build\_prefire_check.py ops\radius\v1770-splitkey --parent=ops\radius\v1765-c5-1pkt-fast` | **PASS，0 err / 2 warn**；两条 warn 都是 `B1 触及 armWorth`，即 §4 论证的那个臂 |
| 静态 | `python -B tools\pack_gate.py ops/radius/v1770-splitkey --strict-warn` | A3–A7 全 **OK**（LF 无 CRLF / `workspace=0` / 敏感串 / 无 PRINTF / 算子名 / 编译面 **152.2 KB** < 390 KB）。唯一 FAIL = 缺平台固定件 `CMakeLists.txt`/`README.md`/`op_host`、`op_kernel` 的 `CMakeLists.txt`，**父包 v1765 一字不差同样 FAIL** ⇒ 平台补件，不是本发引入 |
| **自建** | `python -B build\v1770_splitkey_smallus.py v1770-splitkey 1 40` | **PASS，74/74 组 `REF == B == T` 逐字节全等**（37 用例 × bn∈{1,40}，0 处不一致）；体积 `.text` 139 448 B → 95 632 B（裁掉 43 816 B = 31.42%，x86 参照） |

### 为什么必须自建那一道（五道常设门对这一维**零覆盖**）

五道常设门**全部**经由 1 参 / 2 参包装、以 `SMALL_US = false` 调进内核 ⇒ 它们只证明**默认实例**（= 父包行为）没变。
判题机上 µs 四格跑的恰恰是 `SMALL_US == true` 那个实例，常设门对它一次都没编译过。
[`build/v1770_splitkey_smallus.py`](build/v1770_splitkey_smallus.py)（**新建脚本，不是常设门禁，别写进台账**）编三列逐字节对拍：

* `REF` = 不定义 `RADIUS_HAVE_VEC`（标量链）／`B` = 向量臂 + cells 臂（= 父包）／`T` = 向量臂，cells 臂被裁掉（= µs 档真身）；
* 用例表在运行时**从冻结门禁脚本正则抽取**（`_suite_vec.py` 29 条 + `_suite_cells.py` 8 条 = 37 条），不复制常量；
* 判据 `REF == B == T`，`bn ∈ {1, 40}` 各跑一遍（**74 组全等**，见下）；
* 另报一条**体积读数**（同一份源码编 `SMALL_US=false / true` 两份 `.o` 的 `.text` 差）——
  **这是本机 x86 g++ 的数，只作量级参照**，AICore 的二进制由 CANN 工具链生成，不保证同比例。

**实跑（2026-11-27）**：`REF == B == T` **74/74 组全等**（37 用例 × bn∈{1,40}，0 处不一致）；
体积 `.text` **139 448 B → 95 632 B，裁掉 43 816 B（31.42 %）** —— 那 31 % 就是 cells 三件套及其模板展开。
它**只说明"µs 档实例少了 31 % 的机器码"**，不构成时间证据（换算见 §6）。

## 6. `[UNVERIFIED]` 预期与反证条件

* **ms 四格（c3/c4/c5/c6）：预期严格 0。** `SMALL_US == false` 的实例与父包**同码**（`if constexpr (true)` 的支就是父包原文，
  编译器产出不变）⇒ 这一半是逐字节等价，不是"应该不变"。
* **µs 四格（c1/c2/c7/c8）：主预期 0**（由 §4 的"裁臂不可达"推出，不是拟合）；唯一的正向可能来自体积税：
  AGENTS §0.5 第 2 条的单点读数 **+182 680 B 死码 = 0.005 µs/KB**，按它外推 43.8 KB ⇒ **≈ −0.22 µs**
  ⇒ 落在 c1/c7/c8 的可读档（> 0.05 µs）内，但**低于 c2 的可读门（≥ 0.4 µs）**。`[UNVERIFIED]`：单点外推，不作承诺。
* **反证 / 回滚线**：任一格 WA / RE / `Compile Error`、`mismatches != 0`、µs 四格出现 **> +0.2 µs** 的劣化、
  或 ms 四格出现超噪声变化（那一半本该逐字节同码）⇒ 立即回滚到 `v1765-c5-1pkt-fast`。
  最可能的失败点是 **tiling key 分发**（4 个 key 与入口模板参数顺序 / 类型对不上 ⇒ 编不过、或取到错实例）——
  本地桩对那两行**零校验**（AGENTS §4(d)），这一层只有真机能证。
* **预期均分：≈ 0**（噪声内）。**本发不是提速发**，不要按 AGENTS §0.6 的"预期增益 > +0.5 才发"去衡量它 ——
  它的收益是"后续每一发 ms 臂改动都可归因"。若台账口径要求 +0.5 才算"该发"，本发按**结构性投资**单独记账。

## 7. 风险与已核对项

* `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0)`（入口 **L2294**）**原样保留**：Tiling 模板编程下它是死门（AGENTS §4(a)），
  但删它属于第二个变量 ⇒ 本发不动。它现在随 4 个 key 各实例化一次，仍是死码，不构成风险。
* 4 个 key 全部被覆盖 ⇒ 平台"只覆盖部分 key"的编译报错不触发。
* `m * k >= 65536` 是 `int64_t × int64_t`（host L35/L52 都是 `int64_t`）⇒ 不溢出；c6 量级 ~10⁸ ≪ 2⁶³。
* 单文件 136.4 KB < 390 KB；`workspace=0`（host **L168**）未动；上传集仍是 4 个文件（`NOTES.md` 不上传）。
* 本地 `build/hostwin/stub/ascendc/host_api/tiling/template_argument.h` **没有** `ASCENDC_TPL_BOOL_DECL/SEL`，
  但 `ASCENDC_TPL_ARGS_DECL` / `ASCENDC_TPL_SEL` 都是**丢弃实参的变参宏**（AGENTS §4(d)）⇒ 桩不报错、`host_syntax_check` PASS。
  **这同时说明本地对那两行零校验**，唯一依据是 §2 的真机先例 ⇒ 这一层风险只能由真机第一发来证伪。

## 8. 复现命令（按序）

```
python -B build\_suite_vec.py     v1770-splitkey
python -B build\_suite_cells.py   v1770-splitkey
python -B build\_suite_seg.py     v1770-splitkey
python -B build\_golden_cmp.py    v940-c2vec v1770-splitkey
python -B build\v1032_pc.py      v1770-splitkey 40
python -B build\hostwin\host_syntax_check.py v1770-splitkey
python -B build\_prefire_check.py ops\radius\v1770-splitkey --parent=ops\radius\v1765-c5-1pkt-fast
python -B build\v1770_splitkey_smallus.py v1770-splitkey 1 40      # 自建门（非台账门）
```
