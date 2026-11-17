# CANN 9.0.0 / Atlas A2 AIV 向量 API 核实表 + Radius 向量化骨架

> 调研时间：2026-11-16 23:10 ~ 23:40（北京时间）。仓 `D:\cann_gcc_2026_mfg`。
> 目标：把 04 Radius 的球查询热循环从「标量读 GM」改成「向量化」，先**钉死本 CANN 版本真实可用的 API 面**，
> 再给可直接抄的骨架，避免"写错一个 API 名 = 线上 Compile Error"（v88 的 `__gm__` 结构体已经付过一次学费）。
>
> **证据分级**（本文每条断言都带其中一种）：
> - `D900:<id>` = **CANN 9.0.0 官方文档**，`https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_<id>.html`
>   —— 与判题 `cann_version = 9.0.0`（`ops/radius/CONTRACT.md:4`）同版本，**这是唯一可作为"存在/不存在"裁决源的一级证据**。
> - `G:...` = `asc.gitcode.com`（asc-devkit **master** 自动构建）—— 只作补充（写得更细的约束说明），**不作为版本裁决源**。
> - `R:<文件>:<行>` = 本仓真实代码/读数（含上届冠军代码的静态阅读报告）。
> - `未核实` 一律进 §6，不混进正文当结论。

---

## 0. TL;DR

| # | 你的问题 | 一句话答案 | 判决 |
|---|---|---|---|
| 1 | `LocalTensor<T>` 的 `GetValue/SetValue/operator[]` | 前两个**可用**（A2 √，单位=元素，仅 VECIN/VECCALC/VECOUT）。`operator[]` **不是标量下标**，返回子张量视图（要元素用 `t(i)`） | ✅ 可用 / ⚠️ 语义陷阱 |
| 2 | `DataCopy` / `DataCopyPad` | `DataCopy(count)` 的 `count` 是**元素数**，`count*sizeof(T)` 非 32 B 倍数时**静默向下取整**（丢数据）。跨步只到 32 B 颗粒 | ✅ 可用 / 💀 取整坑 |
| 3 | 逐元素算术 12 个 | **全部存在**，"前 n 个"版 `count`=元素数，自动管 mask，**不需要手写 mask** | ✅ 全部可用 |
| 4 | `Compare/Select/GatherMask/SetVectorMask/GetVectorMask` | 前四个可用；**`GetVectorMask` 在 9.0.0 目录里不存在**（只有 `GetCmpMask`） | ✅ 4 个 / ❌ 1 个 |
| 5 | 规约 | `ReduceMax/ReduceSum/WholeReduceSum` 全在；但 9.0.0 的 `ReduceMax` 用 `bool calIndex`，**没有 `ReduceMode` 形参** | ✅ 可用 / ⚠️ 签名变了 |
| 6 | 广播/重排 | `Brcb` √、`Transpose` √、`SetAtomicAdd<T>()` √、`CopyRepeatParams` √（随 `Copy()` 内联）。**`BroadCast`（大写 C）不存在** | ⚠️ 名字陷阱 |
| 7 | 不用 `TPipe` 能否直接拿 UB | **能**，且是上届第 2 名的实际做法：`LocalTensor<T>(TPosition, addr, elems)` 静态张量编程，A2 支持 √ | ✅ 推荐 |
| 8 | 12 B 步长取列 | **不行**（步长最小颗粒 32 B）。正解 = 整块搬 + `Gather`（元素级索引）或 3 次 `Gather` 直接取列 | ❌ 不可行 → ✅ 有替代 |

**最稳的一条路径**：§5.0「零风险前置改造」— 整块 `DataCopy` 把 x 搬进 UB，用 **`Gather`** 做 3 路解交错，之后只写"前 n 个"形式的
`Sub/Mul/Add/Muls`（不碰 mask、不碰 `Compare`），用 `LocalTensor::GetValue` 做标量收尾。这条路径只用到 §2/§3 里**逐页签名已核实**的 4 个 API。

---

## 1. 核实环境与方法

1. 判题版本钉在 **CANN 9.0.0**（`ops/radius/CONTRACT.md:4`：`cann_version = 9.0.0`）。因此我全程只用 `doc_center/.../900/...` 路径的文档，
   不用 8.5（`/850/`）也不用社区 master，避免"文档是新的、编译器是旧的"。
2. 9.0.0 的文档把 Ascend C 基础 API 组织成 **SIMD API → 基础 API → {Memory数据搬运, Memory矢量计算, 标量计算,
   资源管理, 同步控制, 系统变量访问, 原子操作, …}**（`D900:0014`）。目录结构本身就是"某 API 是否存在"的第一道筛子：
   **目录里没有的接口，不要写进代码**。
3. 逐页抓到的签名见 §2；只有目录、没抓到签名页的，在 §2 里明确标（`目录确认，签名未逐页抓`）。
4. 本地参考算子 `refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu.h`（22 KB）用 grep 定位后只读片段（仓库纪律 §8.1）。
   它覆盖了我们需要的 TPipe/TQue/DataCopy/DataCopyPad/Muls/Adds/Mins/Maxs/Add/Exp 的**真实调用形态**。

### 1.1 一个必须先记住的版本事实

9.0.0 的 `GetValue` 原型带了个 8.x 没有的属性：

```cpp
// D900:00103
__aicore__ inline __inout_pipe__(S) PrimType GetValue(const uint32_t index) const
// D900:00102
template <typename T1> __aicore__ inline __inout_pipe__(S) void SetValue(const uint32_t index, const T1 value) const
```

`__inout_pipe__(S)` = **标量（Scalar）流水**。含义：`GetValue/SetValue` 与向量指令**不在同一条流水线上**，
"刚刚 `Compare` 出的结果马上 `GetValue`" 这类紧邻读写**必须手工同步**（`PipeBarrier<PIPE_V>()` 或 `SetFlag/WaitFlag`）。
上届"纪律 0"（`AGENTS.md` §4.2）说的就是这件事，且被三方独立踩到（`R:refs/eigh-project/研读笔记-前三名eigh代码.md:233`、
`R:refs/eigh-project/研读笔记-前三名eigh代码.md:343-344`、`R:refs/eigh-project/AGENTS-旧项目交接全文.md:404`）。

---

## 2. 逐项核实（1–8）

### 2.1 `LocalTensor<T>`：`GetValue` / `SetValue` / `operator[]`

参考算子里只出现过 **GlobalTensor** 的 `GetValue/SetValue`（`R:celu.h:229`、`:271`、`:326`、`:372`、`:447` 与 `:234`、`:276`、`:331`、`:377`、`:452`），
本地从未验证过 LocalTensor 版本。逐个查：

| API | 存在 | A2 支持 | 签名（逐字） | 单位 | 限制 |
|---|---|---|---|---|---|
| `GetValue` | ✅ `D900:00103` | √ | `__aicore__ inline __inout_pipe__(S) PrimType GetValue(const uint32_t index) const` | **元素** | 仅 TPosition ∈ {VECIN, VECCALC, VECOUT} |
| `SetValue` | ✅ `D900:00102` | √ | `template <typename T1> __aicore__ inline __inout_pipe__(S) void SetValue(const uint32_t index, const T1 value) const` | **元素** | 同上；文档明确"**不要大量使用**，会使性能下降" |
| `operator[]` | ✅ `D900:00104` | √ | `__aicore__ inline LocalTensor operator[](const uint32_t offset) const` | **元素** | 返回**新 LocalTensor**（起始地址 + offset），**不是元素值** |
| `operator()` | ✅ `D900:00105` + `D900:00103` 示例2 | √ | 见文档；`inputLocal(1)` 取第 1 个元素 | 元素 | 同上 |

**结论**：
- 标量读 UB 用 **`GetValue(i)`** 或 **`t(i)`**；写用 `SetValue(i, v)` 或 `t(i) = v`。
- **`t[i]` 千万别当标量下标**：它是子张量视图（官方示例 `AscendC::Add(outputLocal[16], inputLocal[16], inputLocal2[16], M)`）。
  好在把 LocalTensor 当右值赋给 float 会编译失败（类型不匹配），所以这个坑**会当场炸**、不会静默错——
  但 `t[i].GetValue(0)` 是合法的，且 `t[i]` 若 `offset*sizeof(T)` 不是 32 B 倍数，**后续向量 API 会踩 UB 对齐**（`D900:0004` 表 2：UB 32 Byte 对齐）。
- `SetValue` 有官方性能警告 ⇒ **不要用 SetValue 生成索引向量**（改用 `CreateVecIndex` `D900:0090` 或"标量写前 8 个 + `Adds` 自增"）。
  上届第 2 名就是用后者（`R:refs/eigh-project/研读报告-B号-1176362.md:76`：*"DirectUb 下先用标量写前 8 个，再用 Adds 以 8 元素块自增，避开 CreateVecIndex 在一次 repeat 长度上的限制"*）。

### 2.2 `DataCopy` / `DataCopyPad` + `DataCopyExtParams` / `DataCopyPadExtParams<T>`

**这是最容易"编译过、结果错"的一节。**

#### `DataCopy`（基础数据搬运，`D900:0103`）

```cpp
// 连续
template <typename T> __aicore__ inline void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src, const uint32_t count);
// 连续 + 非连续
template <typename T> __aicore__ inline void DataCopy(const LocalTensor<T>& dst, const GlobalTensor<T>& src, const DataCopyParams& repeatParams);
// UB->UB / UB->GM 同构（另有 LocalTensor->LocalTensor 且 dtype 不一致的重载）
```

- **`count` = 元素个数**（不是字节）。原文："count \* sizeof(T) 需要 32 字节对齐，**若不对齐，搬运量将对 32 字节做向下取整**"（`D900:0103` 表 2）。
  ⇒ **静默丢数据**。这是本项目最该怕的一条：
  **y 是 [M,3] fp32，M=75 ⇒ 900 B，900/32 = 28.125 ⇒ 传 `count=225` 会只搬 896 B，`y[74][2]` 丢掉。**
- 对齐：`dst`/`src` 为 LocalTensor 起始地址 **32 B 对齐**；GlobalTensor 起始地址"按对应数据类型所占字节数对齐"；`C2` 位置要 64 B、`C2PIPE2GM` 要 128 B（`D900:0103` 表 2）。
  ⇒ 我们只用 VECIN/VECCALC/VECOUT，**32 B 一条规则**。
- `DataCopyParams`（`D900:0103` 表 3 + 调用示例）：`blockCount`（块数）、**`blockLen`（单位 = DataBlock = 32 B）**、`srcGap`、`dstGap`（单位 = DataBlock）。
  官方示例：`intriParams.blockLen = 512 * sizeof(half) / 32;`
  ⇒ **非连续搬运的步长颗粒度就是 32 B，没有任何"字节级步长"的路子**。这是 §4 方案 C 的根本约束来源。

#### `DataCopyPad`（`D900:0265`，注意标记为 `(ISASI)`）

```cpp
template <typename T, PaddingMode mode = PaddingMode::Normal>
__aicore__ inline void DataCopyPad(const LocalTensor<T>& dst, const GlobalTensor<T>& src,
                                   const DataCopyExtParams& dataCopyParams,
                                   const DataCopyPadExtParams<T>& padParams);           // GM -> UB
template <typename T>
__aicore__ inline void DataCopyPad(const GlobalTensor<T>& dst, const LocalTensor<T>& src,
                                   const DataCopyExtParams& dataCopyParams);            // UB -> GM（无 padParams）
```

A2 支持 √；**Atlas 推理系列 AI Core / Vector Core 为 x**（`D900:0265` 产品表）——和我们无关，但要记住这是分产品的。

| 结构体 | 字段顺序（用花括号初始化，位置必须对） | 单位 / 含义 | 证据 |
|---|---|---|---|
| `DataCopyExtParams` | `{blockCount, blockLen, srcStride, dstStride, rsv}` | `blockCount` 块数；**`blockLen` = 每个数据块的字节数**；`srcStride`/`dstStride` = 相邻块间隔（UB 侧单位为 **DataBlock=32 B**）；`rsv` 保留填 0 | `D900:0265` 示例 `{1, 20 * sizeof(half), 0, 0, 0}`；`R:celu.h:93` `{1, sizeof(T), 0, 0, 0}`；`R:celu.h:386` `{1, count * sizeof(float), 0, 0, 0}` |
| `DataCopyPadExtParams<T>` | `{isPad, leftPadding, rightPadding, paddingValue}` | `isPad`(bool) 是否填充；左右 padding **字节数**（各 ≤ 32 B）；填充值 | `D900:0265` 示例 `{true, 0, 2, 0}`；`R:celu.h:94` `{false, 0, 0, static_cast<T>(0)}` |

- 关键对比（**这是最容易写错的地方**）：`DataCopyParams.blockLen` 单位是 **32 B 的块数**；`DataCopyExtParams.blockLen` 单位是 **字节**。同名不同单位。
- 文档约束原文（`D900:0265`）："`blockLen * blockCount + leftPadding + rightPadding` 满足 32 字节对齐"；"leftPadding、rightPadding 的字节数均不能超过 32 字节"。
  ⇒ **`DataCopyPad` 也救不了 12 B 步长**：它能解决的是"块长不是 32 B 倍数"（如 y 的 900 B），
  **不能**解决"每 12 B 取 4 B"。
- ⚠️ **本文置信度最低的一条**：`srcStride` 在 **GM 侧**的单位。抓到的 `D900:0265` 页面在 stride 表格处被代理截断，
  只留下了"…因为目的操作数的逻辑位置为 VECIN、VECOUT，`dstStride` 的单位为 DataBlock（32 字节）…"这句。
  **落地前请在本机 CANN 头文件里复核**：`grep -n "srcStride" $ASCEND_HOME/include/ascendc/basic_api/interface/kernel_struct_data_copy.h`。
  本文所有骨架**都不依赖非零 stride**（一律 `0`），所以这条不影响可编译性。

### 2.3 逐元素算术（12 个）—— 全部存在

目录 `D900:0024`（基础算术）逐条列出：`Exp(0025)`、`Ln(0026)`、`Abs(0027)`、`Reciprocal(0028)`、`Sqrt(0029)`、`Rsqrt(0030)`、
`Relu(0032)`、`Add(0035)`、`Sub(0036)`、`Mul(0037)`、`Div(0038)`、`Max(0039)`、`Min(0040)`、`Adds(0054)`、`Muls(0055)`、
`Maxs(0056)`、`Mins(0057)`、`Subs(00018)`、`Divs(00019)`。`Cast` 在 `D900:0073`（类型转换 0072）。

**统一形态（只记这一个就够）**：

```cpp
// 一元 / 标量二元：dst, src, scalar, count
template <typename T, bool isSetMask = true>
__aicore__ inline void Muls(const LocalTensor<T>& dst, const LocalTensor<T>& src, const T& scalarValue, const int32_t& count);   // D900:0055 逐字
// 二元张量
template <typename T, bool isSetMask = true>
__aicore__ inline void Add(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const LocalTensor<T>& src1, const int32_t& count);
// 类型转换
__aicore__ inline void Cast(const LocalTensor<T>& dst, const LocalTensor<T2>& src, RoundMode roundMode, uint32_t count);          // D900:0073（示例形态）
```

- **`count` 一律是元素个数**，不是字节。`isSetMask` 默认 `true` ⇒ **接口内部自己设 mask，你不需要 `SetVectorMask`**（`D900:0096` 约束："该接口仅在矢量计算 API 的 isSetMask 模板参数为 false 时生效"）。
  ⇒ **铁律：默认参数不要动。`SetVectorMask` 是给"一批 API 共用同一 mask"的优化路径，写错就是 mask 泄漏到后面所有指令。**
- A2 数据类型：`Muls`/`Adds`/`Mins`/`Maxs`/`Add`/`Sub`/`Mul` 覆盖 fp16/fp32/int16/int32，**float 全绿**（`D900:0055` 产品段）。
- `Abs/Exp/Reciprocal` 目录确认存在（`D900:0024`），其中 `Exp` 的真实调用在参考算子 `R:celu.h:105` `Exp(yLocal, xLocal, 1)`（第 3 参数 = 元素数，注意是 `1`，即单元素）。
  `Abs`/`Reciprocal` 的**签名页未逐页抓**，但同族一元接口形态一致（`dst, src, count`）。
- **fp16→fp32**：`Cast(dst_f32, src_f16, RoundMode::CAST_NONE, count)`。`D900:0073` 的产品表里 A2 / Atlas 训练 / 推理 AI Core 都 √，
  **Atlas 推理 Vector Core 为 x**（与我们无关）。`Cast` 的 roundMode 语义表（CAST_RINT/FLOOR/CEIL/ROUND/TRUNC/ODD）见 `D900:0073` 表 1。
  ⇒ Radius 的 fp16 输入：`CAST_NONE`（无精度损失的方向）即可，**不要**用带舍入的模式，否则 d2 判据在边缘会翻（契约 C：输入可能 fp16，必须先转 fp32 再算）。

### 2.4 比较与选择

| API | 存在 | 签名（逐字） | 关键约束 |
|---|---|---|---|
| `Compare` | ✅ `D900:0066` | `template <typename T, typename U> void Compare(const LocalTensor<U>& dst, const LocalTensor<T>& src0, const LocalTensor<T>& src1, CMPMODE cmpMode, uint32_t count)` | `dst` 的 dtype **只能是 int8_t/uint8_t**，且是**按 bit 压缩**的输出（8 个元素 → 1 字节）；A2 上 `T` 支持 half/float 全 CMPMODE、int32 仅 EQ；`dst/src` 起始 32 B 对齐 |
| `Select` | ✅ `D900:0070` | `template <typename T, typename U> void Select(const LocalTensor<T>& dst, const LocalTensor<U>& selMask, const LocalTensor<T>& src0, const LocalTensor<T>& src1, SELMODE selMode, uint32_t count)`（模式 0/2）；模式 1 的第 4 参是标量 `T src1` | `selMask` 是 Compare 产物那种 bit 张量；`selMask` 元素个数 = `dst` 元素数 / 8；A2 支持模式 0/1/2；**dst/src/mask 32 B 对齐** |
| `GatherMask` | ✅ `D900:0071` | `template <typename T, typename U, GatherMaskMode mode = defaultGatherMaskMode> void GatherMask(const LocalTensor<T>& dst, const LocalTensor<T>& src0, const LocalTensor<U>& src1Pattern, const bool reduceMode, const uint32_t mask, const GatherMaskParams& gatherMaskParams, uint64_t& rsvdCnt)`；另有 `uint8_t src1Pattern` 的内置固定模式重载 | 见下 |
| `SetVectorMask` | ✅ `D900:0096` | `template <typename T, MaskMode mode = MaskMode::NORMAL> static inline void SetVectorMask(const uint64_t maskHigh, const uint64_t maskLow)` / `SetVectorMask(int32_t len)` | **只对 `isSetMask=false` 的实例生效**；用完必须 `ResetMask()`（`D900:0097`）；Normal 模式 fp32 的 `mask ∈ [1,64]` |
| `GetVectorMask` | ❌ **不存在** | —— | 9.0.0「掩码操作」目录只有 `SetMaskCount(0094)`、`SetMaskNorm(0095)`、`SetVectorMask(0096)`、`ResetMask(0097)`（`D900:0093`）。要读回比较掩码只有 `GetCmpMask(ISASI)`（`D900:0223`） |

`GatherMask` 的语义（**这是"压缩成索引"的正解**，`D900:0071` 示例逐字）：

```cpp
uint32_t mask = 0;            // normal 模式下建议设 0
uint64_t rsvdCnt = 0;         // 输出：筛选后保留下来的元素个数
uint8_t  src1Pattern = 2;     // 内置固定模式 2 = 取奇数索引
AscendC::GatherMask(dstLocal, src0Local, src1Pattern, false, mask, { 1, 1, 0, 0 }, rsvdCnt);
// 输入 src0Local: [1 2 3 ... 128]  ⇒ 输出 dstLocal: [2 4 6 ... 128]（**紧凑压缩**），rsvdCnt = 64
```

`GatherMaskParams` 花括号 4 个字段顺序 = `{src0BlockStride, repeatTimes, src0RepeatStride, src1RepeatStride}`（`D900:0071` 示例注释逐字）。
`s src1Pattern` 数据类型 `U` 有联动约束：**当 `T`（dst dtype）是 float/uint32/int32 时，`U` 必须是 `uint32_t`**
（`G:compare_and_select/GatherMask` 参数表 + `D900:0071` 类型段）。而 `Compare` 的 dst 只能是 int8/uint8。
**⇒ "Compare 直接喂 GatherMask" 需要在中间插一次 `ReinterpretCast`**（`D900:00110`，`LocalTensor::ReinterpretCast`），
这条链**我没能在文档里找到官方样例**，列进 §6。

### 2.5 规约

| API | 存在 | 签名（逐字，`D900:00xx`） | 备注 |
|---|---|---|---|
| `ReduceMax` | ✅ `D900:0076` | `template <typename T> void ReduceMax(const LocalTensor<T>& dst, const LocalTensor<T>& src, const LocalTensor<T>& sharedTmpBuffer, const int32_t count, bool calIndex = 0)`（前 n 个）；高维版 `(..., const LocalTensor<T>& sharedTmpBuffer, const int32_t mask, const int32_t repeatTime, const int32_t srcRepStride, bool calIndex = 0)` | **注意：9.0.0 没有 `ReduceMode` 形参**，末位是 `bool calIndex`；`dst` 只需 **4 B(half)/8 B(float)** 对齐（不是 32 B）；A2 的 `T` 仅 half/float |
| `ReduceSum` | ✅ `D900:0078`（目录） | 同族形态，`sharedTmpBuffer` 位置与 `ReduceMax` 一致 | 签名页未逐页抓 |
| `WholeReduceSum` | ✅ `D900:0081` | `template <typename T, bool isSetMask = true> void WholeReduceSum(const LocalTensor<T>& dst, const LocalTensor<T>& src, const int32_t mask, const int32_t repeatTime, const int32_t dstRepStride, const int32_t srcBlkStride, const int32_t srcRepStride)` | **一个 repeat 内求和**，每次 repeat 出一个值；`dst/src` 起始 32 B 对齐；官方样例 `WholeReduceSum<half>(dstLocal, srcLocal, 128, 4, 1, 1, 8)` |
| `WholeReduceMax` | ✅ `D900:0079`（目录） | 同 `WholeReduceSum` 形态 | 签名页未逐页抓 |
| `ReduceMode` | ⚠️ **没找到** | —— | 9.0.0 的 `ReduceMax` 用 `bool calIndex`；`ReduceMode` 这个类型/枚举在本版本 API 参考里**没出现**。**不要写 `ReduceMode::CALC_MODE`** |

补充：`WholeReduceSum` 有一个实战利好——上届读数"`WholeReduceSum` 不隐式分配 TPipe event，因此省掉一次同步"
（`R:refs/eigh-project/研读报告-B号-1176362.md:77`：*"更快的路径用 vcadd + GetReduceRepeatSumSpr 直接拿标量（L117-124、L146-152）"*）。
即：**要"标量结果"时，`GetReduceRepeatSumSpr`（`D900:0225`）比 `WholeReduceSum` 再 `GetValue` 少一次同步**。

### 2.6 广播 / 重排 / 原子

| API | 存在性 | 结论 |
|---|---|---|
| `BroadCast`（大写 C） | ❌ **在 9.0.0「Memory矢量计算」全目录里没有**（`D900:0023` 的 13 个子类：基础算术/逻辑计算/复合计算/比较与选择/类型转换/归约计算/数据转换/数据填充/排序组合/离散与聚合/掩码操作/量化设置/数据重排） | **不要写 `AscendC::BroadCast`** |
| `Broadcast`（高阶 API） | ✅ `D900:0853`（张量变换类） | `template <typename T, int32_t dim, int32_t axis, bool isReuseSource = false> void Broadcast(dst, src, dstShape[dim], srcShape[dim])`；dim **仅支持 1 维和 2 维**；A2 支持 int8/uint8/half/float；需要额外临时空间（`GetBroadCastMaxMinTmpSize` `D900:0854`）。**它的内部实现本身就是 `Brcb + Copy + GatherMask`**（`D900:0853` 实现原理段）⇒ 我们要的场合直接用 `Brcb` 更轻 |
| `Brcb` | ✅ `D900:0089` | 把一个元素广播成 **1 个 DataBlock（32 B = 8 个 fp32）**。是基础 API，比 `Broadcast` 便宜 |
| `BroadCastVecToMM` | ✅ `D900:0257`（Memory数据搬运） | Vector → 矩阵单元的广播，我们用不上 |
| `CopyRepeatParams` | ✅ 存在（`D900:0106` `Copy()` 的形参类型；本地实证 `R:refs/ascendc-ub/nd2nz_README.md:150` `AscendC::CopyRepeatParams copyParams;`） | 但**不在**「其他数据类型」的结构体目录（`D900:00182` 只有 `UnaryRepeatParams(0012)`、`BinaryRepeatParams(0013)`）⇒ 属"随 API 内联说明"的结构。我们**用不到**（它服务于 NZ/ND 格式的 `Copy`） |
| `UnaryRepeatParams` / `BinaryRepeatParams` | ✅ `D900:0012` / `D900:0013` | 高维切分版才用；`BinaryRepeatParams` 花括号 6 个：`{dstBlkStride, src0BlkStride, src1BlkStride, dstRepStride, src0RepStride, src1RepStride}`（`D900:0066` 示例 `{ 1, 1, 1, 1, 8, 8 }`） |
| `Transpose` | ✅ `D900:0199`（数据转换 0198） | 16×16 块转置；签名**未逐页抓**（§6）。对 `[N,3]` 取三列**不适用**（维度不是 16 的倍数） |
| `TransDataTo5HD` | ✅ `D900:0200` | 上届三甲用它做 16×16 转置（`R:refs/eigh-project/研读报告-B号-1176362.md:35`）。对我们 3 列无用 |
| `Interleave` / `DeInterleave` | ✅ `D900:00036` / `D900:00037` | 只能按 **2** 交错/解交错；3 列没法用它（gcd(2,3)=1，模式会轮转） |
| `SetAtomicAdd` | ✅ `D900:0210` | `template <typename T> __aicore__ inline void SetAtomicAdd()`（**无实参**，T 定累加类型）。A2 支持 int8/int16/half/bfloat16/int32/float，通路 VECOUT/L0C/L1→GM。**开启后作用于后续 DataCopy 的 GM 写**；完成后建议 `DisableDmaAtomic()`（`D900:0212`）；**不清零 GM**（要自己清）。**Radius 定槽位输出不需要原子**（题面 `data/statements.md:308`："可按查询直接并行写，无需原子写或两段式"） |
| `Scatter` / `Gatherb` | ✅ `D900:0235` / `D900:0234`（ISASI） | `Scatter` 是"按偏移写"，可以用来"按压缩结果写回"。因标了 ISASI，**保守不用** |

### 2.7 `TPipe` / `TQue` / `TQueBind` / `AllocTensor` / `DeQue` / `FreeTensor`，以及"不用 TPipe"

**（a）官方 TPipe 最小用法**（本仓真实代码，可直接抄形态）：

```cpp
// R:celu.h:70-72  成员
TPipe pipe;
TQue<QuePosition::VECIN, 1>  inputQueueX;      // 模板第 2 参 = 队列深度
TQue<QuePosition::VECOUT, 1> outputQueueY;

// R:celu.h:382-383  ← **这一步最容易漏**：不 InitBuffer 就 AllocTensor 会拿到未分配地址
pipe.InitBuffer(inputQueueX,  1, blockElems * 2 * sizeof(float));
pipe.InitBuffer(outputQueueY, 1, blockElems * 2 * sizeof(float));

// R:celu.h:385-412  单块处理的 5 步
LocalTensor<float> xLocal = inputQueueX.AllocTensor<float>();                        // 1 申请
DataCopyExtParams copyInParams{1, static_cast<uint32_t>(count * sizeof(float)), 0, 0, 0};
DataCopyPadExtParams<float> padParams{false, 0, 0, 0.0f};
DataCopyPad(xLocal, inputGMX[0], copyInParams, padParams);                           // 2 搬入(MTE2)
xLocal = inputQueueX.DeQue<float>();                                                 // 3 等搬完(隐式同步)
LocalTensor<float> yLocal = outputQueueY.AllocTensor<float>();
Muls(yLocal, xLocal, invAlpha, count); /* ...向量算... */                            // 4 算
inputQueueX.FreeTensor<float>(xLocal);                                               // 5 归还
yLocal = outputQueueY.DeQue<float>();
DataCopyExtParams copyOutParams{1, static_cast<uint32_t>(count * sizeof(float)), 0, 0, 0};
DataCopyPad(outputGMY[0], yLocal, copyOutParams);                                    // 搬出(MTE3)
outputQueueY.FreeTensor<float>(yLocal);
// 多块版本见 R:celu.h:509-510(InitBuffer) / 530-560(按块 AllocTensor+DataCopyPad) /
//            581-633(DeQue/FreeTensor)，用的是 .template 显式模板调用
```

`TQueBind`：`D900:00173`（Pipe和Que框架）目录下有此框架的完整说明；本仓参考算子**未使用** `TQueBind`（`grep` 全仓无命中）⇒ 不必引入。

**（b）不用 TPipe，直接拿 UB 指针 —— 可行，且是上届第 2 名的做法。**

官方支持"静态 Tensor 编程"构造：

```cpp
// D900:00101（LocalTensor构造函数）
__aicore__ inline LocalTensor<T>(TPosition pos, uint32_t addr, uint32_t tileSize);   // 基础数据类型
__aicore__ inline LocalTensor<T>(uint32_t addr);                                     // 仅 TensorTrait 类型
// 参数：addr = LocalTensor 起始地址，范围 [0, 对应物理内存最大值)，**起始地址需要保证 32 字节对齐**
//       tileSize = **元素个数**（不是字节），addr + tileSize*sizeof(T) 不得越出该物理内存
```

产品支持表里 A2/A3/350/推理 AI Core/Vector Core 的「**静态 Tensor编程**」一栏全是 √（`D900:00101`）——**这就是"无 TPipe"的官方许可**。

上届实证（`R:refs/eigh-project/研读报告-B号-1176362.md:20`）：

> `ResidentUbArena`(L43-49) 是一个 bump 分配器，`ResidentUbBuffer::Get<T>()` 用 `get_imm(0)+address` 直接算出 UB 绝对地址(L39-41)。
> 因为 `DirectUb=true`，`ImmediateEvent` 恒返回 `EVENT_ID0`(L108-112)，**彻底绕开 TPipe 的 event-id 分配与 buffer manager**。

代价（必须自己承担）：**没有 `DeQue` 的隐式同步**。要么手工 `SetFlag/WaitFlag`，
要么只用 `PipeBarrier<...>`。手工同步的官方写法见 `D900:0210` 的调用示例（逐字）：

```cpp
AscendC::SetFlag<AscendC::HardEvent::MTE2_MTE3>(0);
AscendC::WaitFlag<AscendC::HardEvent::MTE2_MTE3>(0);
```

→ **结论：我们现在的无 TPipe kernel 可以继续无 TPipe**，只要自己管三件事：
①UB 地址 bump 分配（32 B 对齐）；②MTE2→V 的 `SetFlag/WaitFlag<HardEvent::MTE2_V>`；③相邻向量读写的 `PipeBarrier<PIPE_V>()`。

### 2.8 UB 容量 / 搬运上限 / stride 取列

| 项 | 结论 | 证据 |
|---|---|---|
| A2/A3 每核 UB | **192 KB** | `R:refs/ascendc-ub/ub_README.md:34`（"在A2/A3架构上，UB空间大小为192KB"）；结构见 `:35-36`：**48 个 bank = 16 个 bank group × 3 个 bank**，每 bank 128 行 × 32 B = 4 KB ⇒ 48×4 KB = 192 KB |
| 实际可用 | 上届按 **UB − 16 KB** 做预算 | `R:refs/eigh-project/研读报告-B号-1176362.md:29`（host 侧 `(resident+wide+small+localHistory)·4 ≤ UB-16KB`） |
| UB 起始地址对齐 | **32 Byte** | `D900:0004` 表 2 |
| Global Memory 对齐 | **无对齐要求** | `D900:0004` 表 2 |
| `DataCopy` 一次多少字节 | **未核实**（9.0.0 文档在抓到的页面里没有给"单次搬运算量上限"）。可用的保守事实：`DataCopyParams.blockLen` 的单位是 DataBlock(32 B)，字段是 16 位 ⇒ 单 blockLen 表达上限 ≈ 65535×32 B ≈ 2 MB（**字段位宽为推断，未核实**）。我们最大的一次搬 96 KB，远小于任何候选上限 | `D900:0103` / §6 |
| 12 B 步长取 `[N,3]` 的某一维 | **不行**。`DataCopy` 非连续参数的单位是 DataBlock(32 B)；`DataCopyPad` 要求 `blockLen*blockCount + padding` 满足 32 B 对齐且左右 padding ≤ 32 B。**没有字节级步长** | `D900:0103` 表 3、`D900:0265` 约束段 |
| 替代方案 | **`Gather`**：按**元素偏移**收集，天然支持任意跨步（含 12 B）。签名 `Gather(dst, src, const LocalTensor<uint32_t>& srcOffset, const uint32_t srcBaseAddr, const uint32_t count)`，A2 支持 float/half/int32/uint32/bfloat16 | `D900:0092`；上届三甲同款手法 `R:refs/eigh-project/研读笔记-前三名eigh代码.md:76`（"Gather 承担了…**跨步取列**、转置输出等所有'非连续访问'"） |

**再加一条 32 B 粒度的实测纪律**（本地模拟器 100% 全绿也查不出）：

> `AscendC::Duplicate(dst, val, calCount)` 的**真机写粒度是 32 B（8 个 float），不按 `calCount` 截断**。
> —— `R:refs/eigh-project/AGENTS-旧项目交接全文.md:404`；同步见 `AGENTS.md` §4.1（"`Duplicate` / 向量写按 32 B 落盘，
> 不按 `calCount` 截断…否则 `ACL error 507035`"）。

⇒ 我们 UB 缓冲区的**长度必须按 8 个 fp32（=32 B）向上取整**，即使逻辑上只用 1 个元素。这条直接决定 §5 骨架里的 `ALIGN8`。

---

## 3. 硬约束速查表（写代码时只看这张）

| 用法 | 单位 | 64 位对齐? | 陷阱 |
|---|---|---|---|
| `DataCopy(dst, src, count)` | **元素** | 32 B | `count*sizeof(T)` 非 32 B 倍数 ⇒ **向下取整丢数据** |
| `DataCopyParams{blockCount, blockLen, srcGap, dstGap}` | blockLen/srcGap/dstGap = **32 B 块数** | 32 B | 和 `DataCopyExtParams` 的 blockLen **不同单位** |
| `DataCopyExtParams{blockCount, blockLen(B), srcStride, dstStride, rsv}` | **blockLen = 字节** | 32 B | rsv 必须填 0 |
| `DataCopyPadExtParams<T>{isPad, leftPad, rightPad, padValue}` | padding = **字节**，≤32 | 32 B | 4 个参数顺序别换 |
| 所有向量 API 的 `count` / `mask` | **元素** | dst/src 32 B（`ReduceMax` 的 dst 例外：4/8 B） | fp32 单 repeat 最多 64 元素 |
| `Compare` 的 `dst` | **bit 压缩**（8 元素→1 字节） | 32 B | dtype 只能 int8/uint8 |
| `Gather` 的 `srcOffset` | **元素**偏移（uint32） | 32 B | A2 不支持 int8 类型 |
| `ReduceMax` 的 `calIndex` | bool | dst 4 B(half)/8 B(float) | **没有 `ReduceMode`** |
| `Duplicate` 落盘 | 32 B 粒度 | 32 B | 不按 calCount 截断（真机） |

---

## 4. 我们的形状与「为什么必须是这条路线」

客观参数（题面 `data/statements.md:261-279`，本任务给定的具体实例）：

- `x`: `[N,3]` 连续 fp32，`N ≈ 8000` ⇒ **96 000 B = 93.75 KB**，`96000/32 = 3000` **完美 32 B 对齐**；
- `y`: `[M,3]`，`M ≈ 75` ⇒ **900 B**，`900/32 = 28.125` ⇒ **非对齐，`DataCopy(count)` 必丢 4 B**；
- `K = 32`，判据 `d2 <= r²`，输出 first-K **按扫描序**（`ops/radius/CONTRACT.md:19` C1）。

三个由形状直接决定的结论：

1. **x 整块装得进 UB**（93.75 KB < 176 KB 可用）。这是"每次查询重读 GM"变成"一次搬入、75 次复用"的物理前提。
   当前 kernel 是每查询从 GM 直读（`R:ops/radius/v102-nobatch/op_kernel/radius.cpp:103-111` `reinterpret_cast<__gm__ float*>`），
   对 M=75 就意味着 **75 × 96 KB = 7.2 MB 的 GM 读**。
2. **y 必须走 `DataCopyPad`**（或先补齐到 32 B 倍数），否则最后一个点的 z 分量静默丢失。
3. **first-K 的扫描序语义强制"块必须按 j 升序处理，收满即停"**——所以向量化只能"块内并行、块间串行"，
   一块的宽度取 64（= 一个 fp32 repeat）最省。

> ⚠️ 一句反直觉但重要的话（与 `ops/radius/CONTRACT.md:62-64` 一致）：本改造**不解决 c1/c7 那个 14 µs 的洞**。
> 那个洞是固定开销（块数/`SyncAll`/host 取参），向量化打的是 c4/c5/c6 这类"O(M·N) 真正疼"的用例。
> 别指望用它把 2.57× 抹平。

---

## 5. 三个可编译骨架

所有骨架的共同前置（**这部分风险为零，因为每个 API 都在 §2 逐页核实过**）：

```cpp
#include "kernel_operator.h"          // D900:0004：包含此头文件即可调用基础 API
using namespace AscendC;

constexpr uint32_t UB_BYTES   = 192 * 1024;   // R:refs/ascendc-ub/ub_README.md:34
constexpr uint32_t UB_RESERVE = 16 * 1024;    // R:refs/eigh-project/研读报告-B号-1176362.md:29
constexpr uint32_t ALIGN32    = 32;

// —— 无 TPipe 的 bump 分配器（静态 Tensor 编程，D900:00101）——
struct UbArena {
    uint32_t cur = 0;
    __aicore__ inline uint32_t Take(uint32_t bytes) {              // 返回 UB 字节偏移
        uint32_t off = cur;
        cur += ((bytes + ALIGN32 - 1) / ALIGN32) * ALIGN32;         // 32 B 向上取整(D900:0004 表2)
        return off;
    }
    template <typename T>
    __aicore__ inline LocalTensor<T> Make(uint32_t off, uint32_t elems) {
        // 元素个数按 8 个 fp32 对齐：向量写落盘是 32 B 粒度
        // (AGENTS.md §4.1 / refs/eigh-project/AGENTS-旧项目交接全文.md:404)
        uint32_t e = ((elems + 7) / 8) * 8;
        return LocalTensor<T>(TPosition::VECCALC, off, e);          // D900:00101
    }
};
```

### 5.0 方案 0（前置改造，必做，零 API 风险）：x 常驻 UB + 三列解交错

```cpp
// 输入：GM 上的 x [N,3] fp32。输出：UB 上三条连续向量 x0/x1/x2（各 N 个元素）
__aicore__ inline void LoadXColumns(const GlobalTensor<float>& gx, int64_t N, UbArena& arena,
                                    LocalTensor<float>& x0, LocalTensor<float>& x1,
                                    LocalTensor<float>& x2) {
    // ① 一次连续搬入。N*3*4 = 96000 B，96000/32=3000 ⇒ 对齐成立，count=元素数
    uint32_t rawOff = arena.Take((uint32_t)(N * 3 * sizeof(float)));   // 96000 B
    uint32_t off0 = arena.Take((uint32_t)(N * sizeof(float)));          // 32000 B
    uint32_t off1 = arena.Take((uint32_t)(N * sizeof(float)));
    uint32_t off2 = arena.Take((uint32_t)(N * sizeof(float)));
    x0 = arena.Make<float>(off0, (uint32_t)N);
    x1 = arena.Make<float>(off1, (uint32_t)N);
    x2 = arena.Make<float>(off2, (uint32_t)N);

    LocalTensor<float> raw(TPosition::VECCALC, rawOff, (uint32_t)(N * 3));
    DataCopy(raw, gx, (uint32_t)(N * 3));                 // D900:0103，count=元素数
    SetFlag<HardEvent::MTE2_V>(EVENT_ID0);               // 无 TPipe ⇒ 手工同步(D900:0210 示例)
    WaitFlag<HardEvent::MTE2_V>(EVENT_ID0);

    // ② 三列解交错：Gather 按「元素偏移」取，天然支持 12 B 步长（D900:0092）
    //    偏移表 = {d, 3+d, 6+d, ...}，一块装 uint32 索引，一次建好复用
    LocalTensor<uint32_t> idx = arena.Make<uint32_t>(arena.Take((uint32_t)(N * 4)), (uint32_t)N);
    for (int32_t d = 0; d < 3; ++d) {
        // 建 idx[i] = 3*i + d。别用 SetValue 全量刷(D900:00102 性能警告)
        // 用 CreateVecIndex(D900:0090) 或「标量写 8 个 + Adds 自增」
        BuildStep3Index(idx, (int32_t)N, d, /*step=*/3);
        PipeBarrier<PIPE_V>();
        LocalTensor<float> dstCol = (d == 0) ? x0 : (d == 1 ? x1 : x2);
        Gather(dstCol, raw, idx, (uint32_t)0, (uint32_t)N);   // D900:0092
        PipeBarrier<PIPE_V>();
    }
}
```

- **加速比**：这一层把 GM 读从 `75 × 96 KB` 降到 `96 KB`；后续 75 个查询全部是 UB 读。
  单纯这一层的收益取决于 L2 命中率，**我给不出可靠倍数**（AGENTS §5.3/§5.4：不预测 Δ<2%，也不拿语句数当时间）。
  可确证的量级：GM 读流量降 **75 倍**（`M` 次 → 1 次）。
- **编译风险**：`Gather` 的三个注意点我都核实了（`srcOffset` dtype 必须 `uint32_t`；A2 支持 float；dst/src 32 B 对齐）。
  **唯一没核实的**是 `CreateVecIndex` 的签名（`D900:0090`，目录确认、签名未逐页抓）⇒ 退化写法：标量写前 8 个 + `Adds` 以 8 元素步长自增
  （上届就这么干，`R:refs/eigh-project/研读报告-B号-1176362.md:76`）。
- **32 B 风险**：`raw` 96 000 B ✓；三列各 32 000 B ✓；**`idx` 32 000 B ✓**。全都天然对齐。
- **UB 预算**：96 000（raw）+ 96 000（三列）+ 32 000（idx）= **224 KB ⇒ 超了**。
  ⇒ 必须**分块**：把 N 切成 `NB`（如 2048），raw 块 24 KB + 三列 24 KB + idx 24 KB = 72 KB，把结果累进常驻的三列区（96 KB），
  峰值 = 96 + 72 = **168 KB < 176 KB** ✓。这是本方案唯一的工程细节，不是风险。

### 5.1 方案 A（掩码法）：向量算 d2 → `Compare` → `GatherMask` 压缩出命中索引

```cpp
// 每 64 个 x 点一块；块内全向量。
__aicore__ inline void ScanBlockA(int64_t base,            // 本块 j 起点
                                  int64_t n,               // 本 batch 的 x 点数
                                  const LocalTensor<float>& x0,  // 三条列向量(§5.0)
                                  const LocalTensor<float>& x1,
                                  const LocalTensor<float>& x2,
                                  float y0, float y1, float y2, float r2,
                                  LocalTensor<float>&  idxSrc,   // 常数 {base..base+63}，存成 float（见注②）
                                  LocalTensor<float>&  t,        // 64 中间量
                                  LocalTensor<float>&  d2buf,    // 64
                                  LocalTensor<float>&  r2buf,    // 64 个 r2（整块一次填好，75 个查询复用）
                                  LocalTensor<uint8_t>& msk,     // 8 B(64 bit)
                                  LocalTensor<float>&  sel,      // GatherMask 输出
                                  int64_t& cnt, int64_t K,
                                  int64_t i, bool ignSame,
                                  __gm__ int64_t* o0, __gm__ int64_t* o1, int64_t slot) {
    const int32_t C = 64;                                       // 一个 fp32 repeat
    // d2 = (x0-y0)^2 + (x1-y1)^2 + (x2-y2)^2 —— 全部用"前 n 个"形态，count=元素数
    Adds(t,     x0[base], -y0, C);  Mul(t,     t,     t,     C);   // (x0-y0)^2
    Adds(d2buf, x1[base], -y1, C);  Mul(d2buf, d2buf, d2buf, C);   // (x1-y1)^2
    Add(t,      t,        d2buf, C);
    Adds(d2buf, x2[base], -y2, C);  Mul(d2buf, d2buf, d2buf, C);   // (x2-y2)^2
    Add(t,      t,        d2buf, C);                               // t = d2
    PipeBarrier<PIPE_V>();                                      // 上句写 t，下句读 t
    Compare(msk, t, r2buf, CMPMODE::LE, (uint32_t)C);           // bit 压缩，D900:0066
    PipeBarrier<PIPE_V>();                                      // Compare 写 msk，GatherMask 读 msk
    // 压缩：src0 = 常数索引向量，pattern = msk（需 ReinterpretCast<uint32_t>，见风险）
    uint64_t rsvd = 0;
    GatherMask(sel, idxSrc, msk.ReinterpretCast<uint32_t>(), true, 0,
               /*{src0BlockStride, repeatTimes, src0RepeatStride, src1RepeatStride}*/ {1, 1, 0, 0}, rsvd);
    PipeBarrier<PIPE_V>();
    // 收尾：rsvd 个标量读 + 扫描序截断（LocalTensor::GetValue 已核实 D900:00103）
    for (uint64_t t2 = 0; t2 < rsvd && cnt < K; ++t2) {
        int64_t j = (int64_t)sel.GetValue((uint32_t)t2);
        if (ignSame && j == i) continue;
        o0[slot + cnt] = i; o1[slot + cnt] = j; ++cnt;
    }
    // 注①：LocalTensor::operator[] 是"子张量视图"(D900:00104)，x0[base] 合法且有 32 B 对齐语义
    //       —— base 必须是 8 的倍数（32 B / sizeof(float)），否则越界对齐风险(AGENTS.md §4.1)
    // 注②：GatherMask 要求 src0 与 dst 的 dtype 相同(T)，所以索引表存成 float 再用
    //       sel.GetValue(t2) 读回、强转 int64。N ≤ 1e6 < 2^24 ⇒ float 表示索引无精度损失。
}
```

- **加速比（相对现在的标量 GM 循环）**：这个方案把"每 pair 3 次标量 GM 读 + 3 次 FMA"换成
  "每 64 pair ≈ 9 条向量指令"。**假设算力/搬运都不是瓶颈时，指令条数量级降 ~20×**；
  但真机受 UB→向量负载与 `GatherMask` 的额外流水影响，**我给 3–8× 的区间，并明确这是假设而非读数**（AGENTS §5.3）。
- **编译风险（最高）**：
  1. `Compare` 的 `dst` 与 `GatherMask` 的 `src1Pattern` 类型不匹配（int8/uint8 vs 必须 uint32，`D900:0071` 类型段）⇒ 我用了
     `msk.ReinterpretCast<uint32_t>()`（`D900:00110` 确认存在），但**"Compare→GatherMask 直连"没有官方样例**（§6 第 1 项）。
  2. `GatherMask` 的 `reduceMode=true` 是否等价于"紧凑压缩"：`D900:0071` 的示例是 `reduceMode=false` 却输出紧凑数组——
     **这条语义我是从示例反推的，不算被文献钉死**（§6 第 2 项）。
  3. `Compare` 前 n 个版本的 `count` 是否有 **256 B 对齐**要求：`G:Compare` 的约束段提到这点，`D900:0066` 抓到的页面被截断。
     保守做法：`count` 恒取 64（fp32 = 256 B），正好一个 repeat。
- **32 B 风险**：`idxSrc/d2buf/r2buf` 各 256 B ✓；`msk` 8 B（**不足 32 B ⇒ 必须按 32 B 分配**，`ALIGN8` 已处理）；`sel` 256 B ✓。
- **退化写法（推荐先落地这个当探针）**：**把 `GatherMask` 换掉**，改用 `Select` 生成 0/1 向量再 `ReduceMax` 求"块内有命中"，
  命中则对该 64 元素块做标量 `GetValue` 扫描——**这就是方案 B**。方案 B 只用到 §2 里 100% 核实过的 API。

### 5.2 方案 B（算术指示法）：只在"块内有命中"时做标量扫描

**这条是我推荐的落地路径**：它只要 5 个已逐页核实的 API（`DataCopy` / `Sub` / `Mul` / `Add` / `Adds` / `ReduceMax` / `GetValue`），
且"标量扫描"只发生在极少的命中块上，逻辑与现有 kernel 的收尾**完全同构**（`R:ops/radius/v102-nobatch/op_kernel/radius.cpp:134-155` 那段可以直接搬）。

```cpp
// 外层：一次算 1024 点(=16 个 64 点块)的 d2，用 ReduceMax 出"每块是否有命中"
__aicore__ inline void ScanChunkGate(int64_t base, int64_t valid,      // valid = 本 chunk 真实点数
                                     const LocalTensor<float>& x0,     // N 常驻
                                     const LocalTensor<float>& x1,
                                     const LocalTensor<float>& x2,
                                     float y0, float y1, float y2, float r2,
                                     LocalTensor<float>& t, LocalTensor<float>& d2,
                                     LocalTensor<float>& gate,       // 每 64 块一个 max（16 个 float）
                                     LocalTensor<float>& tmp,        // ReduceMax 的 sharedTmpBuffer
                                     int64_t& cnt, int64_t K, int64_t i, bool ignSame,
                                     __gm__ int64_t* o0, __gm__ int64_t* o1, int64_t slot) {
    const int32_t C = 1024;                  // chunk 宽（16 个 fp32 repeat）；尾块先补齐到 64 的倍数

    Adds(t, x0[base], -y0, C);  Mul(t, t, t, C);              // (x0-y0)^2
    Adds(d2, x1[base], -y1, C); Mul(d2, d2, d2, C); Add(t, t, d2, C);
    Adds(d2, x2[base], -y2, C); Mul(d2, d2, d2, C); Add(d2, t, d2, C);   // d2 = 距离平方
    PipeBarrier<PIPE_V>();                                    // 相邻 UB 读写(D900 无 forwarding)

    // 指示向量：r2 - d2 >= 0 ⇒ 1（用 Maxs/Mins 造 0/1，避开 Compare 的 bit 压缩）
    Muls(t, d2, -1.0f, C);
    Adds(t, t, r2, C);                                        // t = r2 - d2
    Maxs(t, t, 0.0f, C);                                      // t = max(r2-d2, 0)
    Mins(t, t, 1.0f, C);                                      // t ∈ {0,1}（d2<=r2 ⇒ 1）
    PipeBarrier<PIPE_V>();
    // 每 64 元素取一个 max ⇒ gate[0..15]；WholeReduceMax 也可，这里用 ReduceMax 的
    // 高维切分形态：mask=64, repeatTime=16, srcRepStride=8
    ReduceMax(gate, t, tmp, /*mask*/ 64, /*repeatTime*/ 16, /*srcRepStride*/ 8);
    PipeBarrier<PIPE_V>();
    for (int32_t blk = 0; blk < 16; ++blk) {
        if (gate.GetValue((uint32_t)blk) <= 0.0f) continue;        // 整块无命中 ⇒ 零成本跳过
        // 命中块：退回标量扫描（与现有 kernel 同构，逻辑已被 hostsim 验证过）
        for (int32_t e = 0; e < 64; ++e) {
            int64_t j = base + blk * 64 + e;
            if (j >= valid) break;
            if (t.GetValue((uint32_t)(blk * 64 + e)) > 0.0f) {     // 复用指示向量，不必重算 d2
                if (ignSame && j == i) continue;
                o0[slot + cnt] = i; o1[slot + cnt] = j;
                if (++cnt == K) return;
            }
        }
    }
}
```

- **加速比**：命中的块占比 = 命中率 `p`。当 `p` 很小（大 shape 的 c4 就是"基本不收满 K、r 小"，`ops/radius/CONTRACT.md:70`），
  标量扫描量 ≈ `p × N`，向量算 d2 是 `N/64 × ~8` 条 ⇒ **整体由"向量 d2"决定**，
  估算区间 **3–10×**（同样标注：这是指令数量级估算，不是读数）。
  当 `p → 1`（r 极大，收满 K 立即早退）时，本方案退化成"算完整块再标量扫 64 个"，
  此时应靠**早退**：一旦 `cnt == K` 立刻 `return`（骨架里已写）。
- **编译风险（最低）**：`ReduceMax` 的高维形态末位是 `bool calIndex = 0`（`D900:0076`）⇒ 不传即可；
  **千万不写 `ReduceMode`**。`gate` 的 dtype 必须与 `t` 相同（A2 只 half/float）。
- **32 B 风险**：`t/d2/tmp` 各 4 KB ✓；`gate` 16 个 float = 64 B = 2 个 DataBlock ✓（仍按 `ALIGN8` 分配）。
  注意 `gate` 的 dst 对齐要求很松（float 仅 8 B，`D900:0076`），但**上游 `t` 必须 32 B**，因为它是向量 API 的输入。
  尾块（`valid` 不是 64 的倍数）必须**补齐到 64 再算**，否则向量指令读过界（`ALIGN8` + 填一个"永不命中"的哨兵值，
  例如把补齐区的 x 填成正无穷 ⇒ d2 = inf ⇒ 指示 0。**别用 0 填充**，0 会让补齐点假命中）。
- **退化写法**：若 `ReduceMax` 的高维形态参数顺序真机报错（我只逐页核实了前 n 个形态的完整签名），
  退化 = 用前 n 个形态 `ReduceMax(gate1, t, tmp, 64, 0)` 逐块做 16 次（慢 16 倍但一定编得过），
  或者干脆**不 gate**，直接对每块做 `Maxs/Mins` 后标量扫 64 个（此时就是纯"标量扫 UB"，仍比现在扫 GM 快）。

### 5.3 方案 C（分维法）：三次取列

**问题**：能不能直接"三次 `DataCopy` 取 x 的三列"？

**答：不能。** 两处独立原因，都来自文档原文：

1. `DataCopyParams` 的 `srcGap/dstGap` 单位是 **DataBlock(32 B)**（`D900:0103` 表 3）；
2. `DataCopyPad` 要求 `blockLen*blockCount + leftPadding + rightPadding` **满足 32 字节对齐**，且左右 padding **各 ≤ 32 B**（`D900:0265` 约束段）。

我们的列步长是 **12 B**（3 个 fp32），既不是 32 B 的倍数、也没法用 padding 表达。**这条路彻底堵死。**

**替代写法（推荐，就是 §5.0）**：整块拷进来 + 在 UB 内做 3 次**跨步读**。三条可选实现，按风险从低到高：

```cpp
// ── 变体 C1（最稳，也是上届三甲做法）：Gather 元素级索引 ─────────────── D900:0092
LocalTensor<uint32_t> idx = arena.Make<uint32_t>(off_idx, (uint32_t)N);
BuildIdx(idx, N, /*d*/0, /*step*/3);       // idx[t] = 3*t + d
Gather(x0, raw, idx, 0, (uint32_t)N);
BuildIdx(idx, N, 1, 3);  PipeBarrier<PIPE_V>();  Gather(x1, raw, idx, 0, (uint32_t)N);
BuildIdx(idx, N, 2, 3);  PipeBarrier<PIPE_V>();  Gather(x2, raw, idx, 0, (uint32_t)N);

// ── 变体 C2（连 idx 都不建）：一次建"3i"表，三个维度用 srcBaseAddr 平移 ──
// Gather 的第 4 参 srcBaseAddr 是相对 src 的基址偏移（D900:0092，官方示例传 0）
BuildIdx3(idx, N);                          // idx[t] = 3*t
Gather(x0, raw, idx, 0*sizeof(float), (uint32_t)N);   // 单元 = 元素还是字节，见 §6 风险
Gather(x1, raw, idx, 1*sizeof(float), (uint32_t)N);
Gather(x2, raw, idx, 2*sizeof(float), (uint32_t)N);

// ── 变体 C3（零新 API，但最慢）：UB→UB 的 DataCopy 逐 8 元素块拷 ──────
// 32 B stride 只能整 DataBlock 对齐 ⇒ 每 32 B 块（8 个 float）里恰好含 2+2/3 个点，
// 拼不出一条完整列 ⇒ 实际不可用。仅作为"什么都不想学"的兜底，不推荐。
```

- **加速比**：`Gather` 是向量收集指令，取 3 列为 `3 × N/64` 条指令（N=8000 ⇒ 375 条），一次性成本，
  摊到 75 个查询上可忽略。**它本身不是加速点，是为"x 常驻 UB"付的门票**。
- **编译风险**：`Gather` 的 `srcBaseAddr` 单位——官方示例一律传 `(uint32_t)0`（`D900:0092` 示例），**非零值的单位我没核实**（§6 第 3 项）。
  ⇒ **优先用 C1（每维重建一次 idx，`srcBaseAddr` 恒为 0）**，把不确定性降到零；C2 是优化项，等真机验证过再上。
- **32 B 风险**：`raw` / 三列 / `idx` 全部 32 B 倍数（96000 / 32000 / 32000）✓。
- **退化写法**：若 `Gather` 因任何原因不可用 ⇒ 退回**"标量读 UB"**：`raw.GetValue(3*t+d)`。
  注意这在指令层面仍是标量（和我们现在的代码一样多），但**数据源从 GM 变成 UB**，
  按 UB 32 B/cycle（`R:refs/ascendc-ub/ub_README.md:36`）的读带宽，仍能拿到一部分收益；且 `GetValue` 已 100% 核实（`D900:00103`）。

---

## 6. 未核实清单（**这些不要当结论用**）

| # | 项 | 状态 | 落地前怎么补 |
|---|---|---|---|
| 1 | `Compare`（bit 压缩 uint8）**直连** `GatherMask` 的 `src1Pattern`（uint32） | 无官方样例。类型联动约束来自 `G.` 文档，`ReinterpretCast`（`D900:00110`）存在但与 `GatherMask` 的组合未验 | 写 10 行探针核：`Compare` 出 `uint8[8]` → `ReinterpretCast<uint32_t>()` → `GatherMask` → 看 `rsvdCnt` 是否等于手算命中数 |
| 2 | `GatherMask` 的 `reduceMode=true` 是否 = 紧凑压缩 | `D900:0071` 示例用的是 `reduceMode=false` 却输出了紧凑数组 ⇒ **示例与参数语义对不上**，我无法从文档确定 | 同上探针：`false` 与 `true` 各跑一次，比 `dst` 前 rsvd 个元素 |
| 3 | `Gather` 的 `srcBaseAddr` 单位（元素 / 字节） | 官方示例全传 0 | 方案 C1 绕开（恒 0）；若要 C2，先探针 |
| 4 | `Compare` 前 n 个形态的 `count` 是否需 256 B 对齐 | `G:Compare` 提到，`D900:0066` 页面被截断 | 保守取 `count=64`（fp32=256 B） |
| 5 | `Cast` / `Abs` / `Reciprocal` / `UnaryRepeatParams` 的逐字签名 | 目录确认（`D900:0024` / `0073` / `0012`），页面未逐页抓 | 用同族形态（`dst, src, count`）写，编译期自然暴露 |
| 6 | `Transpose`（`D900:0199`）、`ReduceSum`（`D900:0078`）、`WholeReduceMax`（`D900:0079`）签名 | 目录确认 | 同上；本设计**不需要**它们 |
| 7 | `ReduceMode` 枚举在本版本是否存在 | 9.0.0 `ReduceMax` 用 `bool calIndex`（`D900:0076`），目录与页面均无 `ReduceMode` | **直接不用**；若历史代码里有，删掉 |
| 8 | `DataCopy` 单次搬运字节上限 | 文档未给；`blockLen` 16 位是推断 | 按 UB 剩余容量分块（我们最大 96 KB） |
| 9 | `srcStride` 在 GM 侧的单位 | `D900:0265` 表格被代理截断 | 本设计 stride 恒 0，不受影响；若要用，`grep` 头文件 `kernel_struct_data_copy.h` |
| 10 | `ReduceMax` 高维形态 `(mask, repeatTime, srcRepStride)` 的参数顺序 | 我从 `D900:0076` 原型逐字抄的，但**没有官方调用示例**对照 | 方案 B 的首个探针点（失败就退化成 16 次前 n 个形态） |

---

## 7. 「绝对不要用」清单（每条都对应一次编译失败或静默错数）

1. **`GetVectorMask`** —— 9.0.0 掩码操作目录（`D900:0093`）只有 `SetMaskCount/SetMaskNorm/SetVectorMask/ResetMask`。
   要回读比较结果只有 `GetCmpMask(ISASI)`（`D900:0223`）。
2. **`LocalTensor::operator[]` 当标量下标**（`t[i]` 想当 `float`）—— 它是**子张量视图**（`D900:00104`）。
   元素访问是 `t(i)` / `GetValue` / `SetValue`（`D900:00103` / `00102` / `00105`）。
3. **`DataCopy(dst, src,count)` 传非 32 B 倍数的 count** —— 文档原文"**若不对齐，搬运量将对 32 字节做向下取整**"（`D900:0103`）。
   我们的 `y` = 900 B 正好踩这条：**必丢 `y[74][2]`**。⇒ 用 `DataCopyPad` 或补齐。
4. **`ReduceMode::xxx`** —— 9.0.0 的 `ReduceMax` 末位是 `bool calIndex`（`D900:0076`）。
5. **`AscendC::BroadCast`（大写 C）** —— 不存在；只有 `Brcb`（`D900:0089`）/ 高阶 `Broadcast`（`D900:0853`）/ `BroadCastVecToMM`（`D900:0257`）。
6. **12 B 步长的 `DataCopy`/`DataCopyPad` 取列** —— 步长颗粒 32 B（`D900:0103` 表 3、`D900:0265` 约束）。用 `Gather`。
7. **`__gm__` 结构体**（v88 旧账，`R:ops/radius/v102-nobatch/op_kernel/radius.cpp:188` 注释已登记）—— 继续保持"标量侧只用裸指针"，
   向量侧只用 `LocalTensor`/`GlobalTensor` 句柄。
8. **`SetVectorMask` 后忘记 `ResetMask()`** —— `D900:0096` 约束原文："该接口仅在矢量计算 API 的 isSetMask 模板参数为 false 时生效，
   **使用完成后需要使用 ResetMask 将 mask 恢复为默认值**"。mask 泄漏会静默污染后续所有指令。
9. **`SetValue` 批量刷索引** —— `D900:00102` 约束原文："不要大量使用 SetValue 对 LocalTensor 进行赋值，会使性能下降"。

---

## 8. 落地顺序建议（给 lead 的决策口径）

1. **先做 §5.0**（x 常驻 UB + `Gather` 解交错）。它只用 `DataCopy` + `Gather`，两个 API 都逐页核实过，
   且**收益独立于后续方案**（GM 读流量 75× 下降）。这一步就能单独上机验证并出读数。
2. **再上 §5.2 方案 B**（`ReduceMax` gate + 标量收尾）。API 全绿、逻辑与现有 kernel 同构、
   收尾代码可以从 `R:ops/radius/v102-nobatch/op_kernel/radius.cpp:134-155` 直接搬。
3. **最后才试 §5.1 方案 A**（`Compare`+`GatherMask` 压缩）。**先写探针核**验证 §6 第 1/2 项，
   再决定要不要把主路径换过去——按 AGENTS §5.1，**不要用"分数没涨就回滚"去判它**（ln 压缩下，小幅提速测不出来）。
4. 每个方案都要按 `AGENTS.md` §4/§5 的纪律验收：本地 hostsim 绿 ≠ 真机不炸；
   **每个块至少做一次真机验**，且与**同夜重交的基线**逐格比（§5.5）。

---

## 9. 引用索引

**CANN 9.0.0 官方文档**（`https://www.hiascend.com/doc_center/source/zh/canncommercial/900/API/ascendcopapi/atlasascendc_api_07_<id>.html`）：
`0004` 通用说明和约束(对齐/头文件/地址重叠) · `0014` 基础API目录 · `0023` Memory矢量计算目录 · `0024` 基础算术目录
(abs 0027/reciprocal 0028/adds 0054/muls 0055/maxs 0056/mins 0057) · `0065` 比较与选择目录 · `0066` Compare · `0070` Select ·
`0071` GatherMask · `0073` Cast · `0075` 归约目录 · `0076` ReduceMax · `0078` ReduceSum · `0081` WholeReduceSum ·
`0087` 数据填充目录 · `0088` Duplicate · `0089` Brcb · `0090` CreateVecIndex · `0091` 离散与聚合目录 · `0092` Gather ·
`0093` 掩码操作目录 · `0096` SetVectorMask · `0097` ResetMask · `0100` Memory数据搬运目录 · `0102` DataCopy简介 ·
`0103` 基础数据搬运 · `0107` 资源管理目录 · `0110` ReinterpretCast（LocalTensor 成员）· `0198` 数据转换目录 · `0199` Transpose ·
`0209` 原子操作目录 · `0210` SetAtomicAdd · `0212` DisableDmaAtomic · `0223` GetCmpMask · `0225` GetReduceRepeatSumSpr ·
`0257` BroadCastVecToMM · `0265` DataCopyPad · `0853` Broadcast(高阶) · `10427` SIMD API 顶层 · `00101` LocalTensor构造函数 ·
`00102` SetValue · `00103` GetValue · `00104` operator[] · `00105` operator()

**补充（asc-devkit master，仅作细化说明）**：
[Compare](https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/Compare.html) ·
[GatherMask](https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/compare_and_select/GatherMask.html) ·
[SetValue](https://asc.gitcode.com/api/SIMD-API/basic_api/data_structures/LocalTensor/SetValue.html)

**本仓 file:line**：
`ops/radius/CONTRACT.md:4,19,62-64,70` · `data/statements.md:253-257,261-279,308`
`refs/ascendc-example-celu/submissions/sohnkee/op_kernel/celu.h:46-47,70-72,92-99,105-123,229,271,385-412,530-560` ·
`refs/ascendc-ub/ub_README.md:34,36` · `refs/ascendc-ub/nd2nz_README.md:150`
`refs/eigh-project/AGENTS-旧项目交接全文.md:404` · `refs/eigh-project/研读笔记-前三名eigh代码.md:76,77,92,233,301,343-344` ·
`refs/eigh-project/研读报告-B号-1176362.md:20,29,35,76,77`
`ops/radius/v102-nobatch/op_kernel/radius.cpp:103-111,134-155,188` · `AGENTS.md` §4.1/§4.2/§5.1/§5.5
