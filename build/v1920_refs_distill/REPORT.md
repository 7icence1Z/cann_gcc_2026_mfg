# v1920 · refs 蒸馏报告：微秒级 / rank-1 Ascend C 算子低层手法

> 生成：2026-11-28 · agent `distill-refs-us`（子代理，深度已满，全程自行作业）
> 纪律：**纯研究蒸馏**。未改动任何既有包/脚本，未做 git 写，未提交平台。
> 全部新增文件都在 `build/v1920_refs_distill/` 下。
> 用途：把上届（电力专场 `eigh`）**前三名**与同平台**微秒级 / rank-1** 高分算子代码里的
> 低层手法，蒸馏成可直接搬到本届 `04 点云计算：Radius` 的清单，重点服务
> µs 四格（`5.13 / 4.53 / 5.20 / 4.66 µs`）与 ms 三格（`82 / 67 / 38 µs`）。

---

## 0. 读法与口径（先读这一节，否则数字会被误用）

1. **本报告里的"读数"分三级，逐条标注**：
   - `[REAL]` = 判题机 / 仪器实测，且本仓 `AGENTS.md` 或 `FACTS.md` 有 sid 或探针可查；
   - `[DOC]` = **他队代码注释里的自称实测**（有文件:行号，但我方无法复现）——引用时一律带"自称"；
   - `[UNVERIFIED]` = 我的推算，**必须给出算式 + 反证条件**，不许当结论用。
2. **`[DOC]` 级数字一律不许进预算。** 本报告最重要的一条结论恰好是 `[DOC]` 级，
   所以第 6 节 T3 把**反证判据**写到了可以单发否证的程度。
3. 所有路径都相对仓库根 `D:\cann_gcc_2026_mfg`。
4. 我方现状基准 = `ops/radius/v1791-small-direct-gm`（sid `6b09740885ad43bbe08b4efc`，
   8/8 Pass，平台均分 **34.58**），逐格 µs：`8.320 / 6.927 / 71.541 / 551.681 / 222.454 / 389.594 / 8.930 / 7.273`
   （`ops/radius/v1791-small-direct-gm/NOTES.md`）。
5. **闭线表**（`AGENTS.md` §0.5）是硬约束：本报告第 7 节专门列"看起来很像但**不许发**"的候选，
   并给出它们撞的是哪一条闭线。这比多给一条建议更有价值。

---

## 1. 证据基（实际读过什么）

### 1.1 本仓 `refs/` 一手代码（逐字读过，可引用行号）

| 文件 | 行 | 来源 | 读到的关键手法 |
|---|---|---|---|
| `refs/others/code/op_kernel/tiling_key_linalg_pinv.h` | 26 | 同平台真实提交 | `ASCENDC_TPL_KERNEL_TYPE_SEL` 的**唯一合法写法**（10 个 ARGS_SEL 各 1 个） |
| `refs/others/code/op_host/linalg_pinv.cpp` | 347 | 同上 | 20+ 处 `SetBlockDim` 策略、`SetScheduleMode(1)`、`LaunchWithZeroEleOutputTensors(true)`、UB 资格判定 |
| `refs/others/code/op_kernel/linalg_pinv.cpp` | 253 | 同上 | `VS()/SV()` 一行同步、`GetReduceRepeatMaxMinSpr` 一次 V→S 出值+下标、单 TBuf 手切、`noinline` 热路径 |
| `refs/others/code/op_kernel/pinv_contract.h` | 187 | 同上 | host/kernel **共享 constexpr 布局函数**（`PINV_LAYOUT_FN`） |
| `refs/others/code/op_kernel/pinv_wide.h` | 39 | 同上 | 全部局部变量 `volatile` 阻断重结合 |
| `build/v1920_refs_distill/raw_eigh/op_kernel__linalg_eigh.cpp` | 249 | eigh 队 #1 `hit_lasth0pe` | 编译期 shape、一次 `InitBuffer`、`REGISTER_TILING_DEFAULT` 免拷贝、`EIGH_PAD` 时序填充 |
| `…/raw_eigh/op_host__linalg_eigh.cpp` | 246 | 同上 | `*GetTilingData<T>() = plan;` 一次结构赋值、`GetWorkspaceSizes(1)[0]=0` |
| `…/raw_eigh/op_host__eigh_host_plan.h` | 142 | 同上 | 整个 tiling plan 由 **20 个 `constexpr` 函数在编译期算完**，`static_assert(sizeof==1516)` 焊 ABI |
| `…/raw_eigh/op_kernel__eigh_case_traits.h` | 39 | 同上 | `EighCase<CASE_KEY>` 一格一套 N/B/U/P/Solver |
| `…/raw_eigh/op_kernel__tiling_key_linalg_eigh.h` | 26 | 同上 | **只有一个 uint 模板轴**（CASE_KEY 0..6），**没有** kernel-type 选择器 |
| `build/v1920_refs_distill/raw_gdut/op_kernel__safety_belt_violation_geometry.cpp` | 505 | GDUT（同平台真实提交） | **`ReadTiling`：一次 `DataCopyPad` 32 B 进 UB + `MTE2_S` + `__ubuf__` 直读** |
| `build/v1920_refs_distill/raw_sp/op_kernel__tree_line_spatial_index.h` | 285 | jnu `tree_line_mindistance` | Morton 键 + 硬件 `Sort` + `Extract`、6 轴 SAT 下界、双谓词 `And` 压缩 |
| `build/v1920_refs_distill/raw_sp/op_kernel__tree_line_spatial.h` | 559 | 同上 | **固定 pattern `GatherMask` 免 rsvdCnt 解交错**、`Brcb`、`Fence<>` 一行同步、向量域 argmin+tie-break |

### 1.2 本仓 `refs/` 二手蒸馏文档（153 份已抽出，重点读 6 份）

- `build/v1920_refs_distill/raw_docs/逐行对照_大佬代码__74_eigh族4份对照注释.md`（165 行，全读）
- `…__73_treelinemindistance族7份对照注释.md`（245 行，全读）
- `…__48_我方radius与poisson逐行.md`（175 行，全读）
- `…__76_官方赛季剩余族A对照注释.md`（`GET_TILING_DATA` 3 µs 自称实测的**唯一出处**）
- `…__sync_74.md`（44 行，死亡名单 K449–K456）
- `…__43_各队host层收尾逐行.md`（host 四门派横表，19 队）

### 1.3 官方文档（**本轮自己 `web_fetch` 抓到正文，逐字核对**）

CANN `asc-devkit` master（commit `98df57ee4206`，构建 2026/11/28 16:58:21）：

- [设置合适的核数和算子 Kernel 类型](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/core_count_kernel_type.html)
- [**限制 TilingData 结构大小**](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/limit_tiling_data_size.html) ← **本轮最重要的外部证据**
- [避免 TPipe 在对象内创建和初始化](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/avoid_tpipe_init_in_object.html)
- [核函数内删除 Workspace 相关冗余操作](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/remove_workspace_redundancy.html)
- [设置 DCI 编译选项来减少算子尾开销](https://asc.gitcode.com/guide/operator_practice/simd_operator_optimization/overhead_optimization/dci_compile_option.html)

> ⚠️ 五个子页构成官方"头尾开销优化"完整清单。我方案已闭掉其中 **1 条**（核数 / Kernel 类型），
> **完全没碰其余 4 条**。第 6 节 T3 就是第 2、3 条。

---

## 2. Q1 · 微秒级发射与 tiling / 最小 host

### 2.1 `SetBlockDim` 策略：四个门派，我方属"规则派"

| 队 | 出处 | 写法 | 意图 |
|---|---|---|---|
| whu pinv | `refs/others/code/op_host/linalg_pinv.cpp:42` | `SetBlockDim(std::min<uint64_t>(batch, platform.GetCoreNumAiv()))` | **核数 = 任务数**，绝不多发射 |
| whu pinv（cube 臂）| 同上 `:270,282` | `pairedVectors = min(Aiv, 2*Aic); SetBlockDim(pairedTotal/2);` | ⚠️ **MIX_AIC_1_2 下 1 block = 1 AIC + 2 AIV ⇒ blockDim 要除以 2** |
| whu pinv（LOCAL 臂）| `:190-193` | `SetBlockDim(min(Aiv, max(batch, Aiv/4)))` | 给 batch 少于核数时留一个下限（不要只开 3 个核） |
| eigh #1 | `refs/others/code/op_host/linalg_eigh.cpp` | `context->SetBlockDim(plan.used_cores);` | blockDim 是**编译期 plan 的一个字段**，host 不做算术 |
| snnu fire（我方旧包）| `…__43_…md:36` | `units < blockDim ⇒ blockDim = units` | 任务不足就少开核 |
| GDUT safetybelt | `…__43_…md:76` | **`blockDim` 恒取 8**，四步标定注释全文留在 host 里 | 标定过的常数就别再动 |
| shu（反例）| `…__43_…md:156,226` | 纯 Vector kernel 用 AIC 数设 blockDim | **一半核闲置** |

**我方事实**：`ops/radius/v1791-small-direct-gm/op_host/radius.cpp:161-164`
`int32_t cap = wide_axis ? block_dim : 20;` / `context->SetBlockDim(block_dim);`
⇒ `blockDim = min(AIV核数, m)`，ms 四格 40 / µs 四格 20。
**注意**：eigh #1 的 `QueryAvailableVectorCores` 只用 `GetCoreNumAiv()` 并**钳到 32**
（`refs/others/…` 与 `…__48_…md` 双重确认："只用 `GetCoreNumAiv()`，不用 `Aic*2`，实测会超时"）。
我方 ms 四格用 40 块，在 `MIX_AIC_1_2` 自动下发时是 **40 AIC + 80 AIV**——
`…__43_…md:40-42` 记着这个坑："host `SetBlockDim(40)` 违反 MIX 约定——官方 tiling.cpp 'block dim is the
number of aicube'；40 AIC+80 AIV 超订 → SyncAll 跨波次死锁"。
⇒ **ms 四格的 40 块是一个未解释的既成事实**（`v1702-bd20all` 实测 40→20 反而更慢，
证明 40 块确实在干活），但"它为什么安全"没有证据。这条**只作诊断，不改**（撞 §0.5 闭线 2 的 blockDim 族）。

### 2.2 `tiling_key` 设计：**轴越少越好**，最好只有一格数字

- **eigh #1（冠军）**：`op_kernel__tiling_key_linalg_eigh.h` 全文 26 行，只有
  `ASCENDC_TPL_DATATYPE_DECL(DT_A, C_DT_FLOAT)` + `ASCENDC_TPL_UINT_DECL(CASE_KEY, ASCENDC_TPL_8_BW, ASCENDC_TPL_UI_LIST, 0,1,2,3,4,5,6)`，
  **一个 `ARGS_SEL`，没有 kernel-type 选择器**。`CASE_KEY` 直接当模板实参：
  `KernelLinalgEigh<DT_A, CASE_KEY>`，kernel 内 `static constexpr n_ = EighCase<CASE_KEY>::N`。
- **whu pinv**：10 个 bool 轴（`COMPACT/TAIL/WAVE/LOCAL/GROUP/PIPELINE/WINDOW/CUBE/RECT`），
  每个 `ARGS_SEL` 行末带 `ASCENDC_TPL_KERNEL_TYPE_SEL(...)`。**唯一的 kernel-type 合法写法样本。**
- **seu swiglu**：`…__43_…md:146` per-key 核型——key 32-36/44 = `AIV_ONLY`，**38/39/40 = `MIX_AIC_1_2`**；
  TilingData 只有 `alignas(8) { uint64_t reserved; }` **8 字节**，注释原话
  "Static kernels receive dimensions through template selection, not tiling loads"。
- **xjtu**：`…__43_…md:105-107` host 是薄壳，决策全在**无平台依赖的纯函数规划器**（可 CPU 单测）。

**我方事实**：`op_kernel/tiling_key_radius.h` 二维（`DT_X` × `SMALL_US`），4 个 key 全覆盖，**无 kernel-type 选择器**。
与 eigh #1 同构 ⇒ **这一层已经对齐冠军，不该再动。**

### 2.3 ⭐ 唯一的真缺口：`GET_TILING_DATA` 的 µs 级 prologue

#### 2.3.1 官方原文（本轮 `web_fetch` 逐字）

`limit_tiling_data_size.html`：

> 调用 **GET_TILING_DATA** 宏后，会将 Tiling 信息**从 GM 拷贝到 AI 处理器的栈空间上**，期间会有**拷贝开销**，
> 由于 GM 访问效率较低，同时考虑到栈空间限制，需要限制 TilingData 结构大小。**拷贝耗时为 us 级别，
> 在小 shape 的场景下，进行此类优化收益会更加明显。**

同页给的优化方向：减少不必要字段 / 用最小类型 / 合理排布 / 8 字节补齐；
反例原文点明 **`numBlocks` 完全不必进 TilingData**（`SetSimdNumBlocks` 设过、kernel 用 `GetBlockNum()` 读即可）。

> 🔴 这是**官方亲口承认的 µs 级固定开销**，而且明确说"小 shape 收益更大"——正好是我方的 µs 四格。
> 这条从来没进过我们的闭线表，也没进过我们的实验台账。

#### 2.3.2 他队自称实测（`[DOC]` 级，唯一出处）

`build/v1920_refs_distill/raw_docs/逐行对照_大佬代码__76_官方赛季剩余族A对照注释.md`：

- `:62`（sb/ecjtu 一节，讲 tiling 优化）
  > **tiling 一次 DMA 取回**：`GET_TILING_DATA_WITH_STRUCT 编译器内建 prologue 实测约 3.0µs 落在 aiv_scalar 上`
  > （单次 GM 标量读约 0.48µs）。改成一次 DataCopyPad 把 32B TilingData 搬进 UB 再按结构体读（ReadTiling :199-228）；
- `:324`（"直接抄"清单第 2 条）
  > **【直接抄】手工 DMA 取 TilingData**（sb/GDUT ReadTiling :199-228）——**省 ~3µs/launch**，通用。
- `:305`（横表独有亮点列）：`3µs prologue 实测、消融开关`

#### 2.3.3 我方算账（`[UNVERIFIED]`，但算式全用判题机 `[REAL]` 读数）

`AGENTS.md` §0.5 第 2 条给了两个**空内核**判题机点：

| 探针 | 包 | 读数 |
|---|---|---|
| 1 块空核 | `v579-bd1probe` | `t0(1) = 3.547 µs` |
| 20 块空核 | `v623-entryfloor`（`Process` 里立刻 return） | `t0(20) = 5.090 µs`（c1 单格） |
| prep | `v624-setfloor − v623` | `1.381 µs` |

我现在做一件本仓没人做过的事：**把这两个点代回被撤销的拟合式**。

```
3.466 + 0.0812·B ：
  B=1  ⇒ 3.466 + 0.0812 = 3.5472   vs 实测 3.547   （误差 0.0002 µs）
  B=20 ⇒ 3.466 + 1.6240 = 5.0900   vs 实测 5.090   （误差 0.0000 µs）
```

**两个判题机点被同一组常数精确复现到小数点后三位。**
而 `AGENTS.md` §0.5 把这组常数标成"🔴 撤销：910B2 外机拟合，不是判题机定律"。
撤销**只在 B=40 处成立**（`3.466+3.248 = 6.714 ≠ 12.357`），而 12.357 是 c3 的**含 payload** 读数，
本来就不是 `t0(40)`。⇒ 本仓用"`t0(40)−t0(20)` ÷ 20 = **每块 0.363 µs**"推出的斜率，
分子被 c3 的机身污染了；**用两个真空核点反推的斜率是 0.0812 µs/块**。

推论（**要当结论用前必须先过 3.3 的反证**）：

- `t0 ≈ 3.47 + 0.081·B` ⇒ `t0` 有一个 **≈3.47 µs 的与块数无关的固定项**；
- 一个 1 块空内核要 3.5 µs，**这个数字本身就不可能是"纯发射"**——正常空核发射应在亚微秒级；
- 官方文档说 tiling 拷贝是 µs 级，sb/GDUT 说 ≈3.0 µs ⇒ **这 3.47 µs 的固定项里，主体极可能就是 tiling prologue**；
- 旁证 1：`AGENTS.md` §0.1 第 3 条自己记着"**榜 #2 的 c1 = 5.283 µs，比我们的地板 6.471 还低 1.19 µs**"——
  别人能比"我们的空核地板"还快，只有一种解释：**他们的固定项比我们小**。
- 旁证 2：`tbest` 四格 `5.130 / 4.527 / 5.197 / 4.660` 全部 **≥ 3.547**，但又都 **< 5.090**。
  如果所有人的固定项都是 5.09，没人能跑出 4.527。⇒ **别人的固定项必然 < 4.5 µs**。

⇒ **预期收益上界**：µs 四格各减 0.5–3.0 µs（`[UNVERIFIED]`）。取中位 1.5 µs：

| 格 | 现 µs | −1.5 µs 后 | 现分 | 新分 | Δ均分/8 |
|---|---|---|---|---|---|
| c1 | 8.320 | 6.820 | 45.61 | ~51.4 | +0.72 |
| c2 | 6.927 | 5.427 | 48.80 | ~55.9 | +0.89 |
| c7 | 8.930 | 7.430 | 42.82 | ~48.4 | +0.70 |
| c8 | 7.273 | 5.773 | 47.66 | ~54.4 | +0.84 |

（分按 `100/(1+ln(t/tbest)/ln1.5)` 复算；ms 四格几乎不动 ⇒ **均分 +3.1 左右**。）
**若真拿到 3.0 µs，四格都进 1.15× 以内，均分 +6～+8。**

#### 2.3.4 他队已经做了这个改造（4 个独立样本）

| 队 | 做法 | 出处 |
|---|---|---|
| GDUT safetybelt | **`ReadTiling`**：一次 `DataCopyPad` 32 B → UB，`MTE2_S` 一次等待，`__ubuf__` 直读字段 | `raw_gdut/op_kernel__safety_belt_violation_geometry.cpp:199-228` |
| eigh #1 | **完全不拷**：`REGISTER_TILING_DEFAULT(T)` + kernel 直接读 `__gm__ T*` 的字段（20 个 constexpr 字段，按需取） | `raw_eigh/op_kernel__linalg_eigh.cpp` |
| cuhksz | **按偏移取数**：`*reinterpret_cast<__gm__ uint32_t*>(tiling+28U)`，并用 `static_assert(offsetof(...)==28)` 焊死 ABI | `…__43_…md` 与 `…__36_…md:36` |
| seu swiglu | TilingData 只有 8 字节，**维度全走模板实参** | `…__43_…md:145` |

GDUT 的 `ReadTiling` **逐字**（这是可以直接抄的实现）：

```cpp
/* ---- 1. tiling：一次 DMA 搬入 UB，事件只等 MTE2_S ---- */
__aicore__ inline void ReadTiling(GM_ADDR tilingAddr, GM_ADDR threshold)
{
    pipe_.InitBuffer(tilBuf_, 64U);
    LocalTensor<uint32_t> til = tilBuf_.Get<uint32_t>();
    GlobalTensor<uint32_t> tilGm;
    tilGm.SetGlobalBuffer(reinterpret_cast<__gm__ uint32_t*>(tilingAddr), 8U);
    DataCopyExtParams cpTil{};
    cpTil.blockCount = 1U;
    cpTil.blockLen   = 32U;
    cpTil.srcStride  = 0U;
    cpTil.dstStride  = 0U;
    DataCopyPadExtParams<uint32_t> padTil{};
    DataCopyPad(til, tilGm, cpTil, padTil);
    {
        TEventID evtTil = GetTPipePtr()->FetchEventID(HardEvent::MTE2_S);
        SetFlag<HardEvent::MTE2_S>(evtTil);
        WaitFlag<HardEvent::MTE2_S>(evtTil);
    }
    __ubuf__ SafetyBeltViolationGeometryTilingData* pt =
        (__ubuf__ SafetyBeltViolationGeometryTilingData*)til.GetPhyAddr();
    batch_ = pt->batch;
    waistRatio_ = pt->waistRatio;
    ...
}
```

**关键不是 `DataCopyPad`，是三点**：① 一个事件只等 `MTE2_S`（不建 pipe、不拷结构体）；
② `til.GetPhyAddr()` 拿到**裸 `__ubuf__` 指针**，字段直读；
③ `blockLen` 写的是**字节**（32 B = 8 个 uint32），不是元素数。

#### 2.3.5 第二条官方建议顺带解决：TPipe 不在对象内

`avoid_tpipe_init_in_object.html` 原文：

> 创建 TPipe 对象时，对象初始化**会设置全局变量的 TPipe 指针**，这导致 KernelExample 对象的内存
> **有被外部污染的风险**，此时编译器的编译优化将采取**保守策略，不会对 KernelExample 对象中的
> Scalar 变量进行常量折叠和常量传播**。因此，在任何场景下，我们都建议将 TPipe 对象创建于
> KernelExample 类外部 …… 触发编译器对 KernelExample 类内 Scalar 的编译优化，**减少算子 Scalar 指令耗时**。
> 【性能对比】Scalar 优化效果显著，平均时间从 **281us 减少到 236us，下降 17%**；
> 平均 scalar_time 时延占比从 **21% 下降到 17%**。

**我方现状**：`KernelRadius` **类内没有 TPipe 成员**（全仓 `LocalTensor(TPosition::VECCALC, 偏移, 长度)` 手切，
`ops/radius/v1791-small-direct-gm/op_kernel/radius.cpp:1927-1941`）——这一半我们已经赢。
**但 `GET_TILING_DATA_WITH_STRUCT` 是在 kernel 函数作用域内建 `TPipe`/`TBuf` 的**
（`radius.cpp:2478-2479`），所以"类内 Scalar 被保守化"这个副作用**照样命中**：
`KernelRadius` 里 `args_`（≈15 个标量）+ `td_`（48 B 结构体副本）都拿不到常量折叠。
⇒ **T3 一次改动同时满足官方头开销清单的第 2、3 条。**

#### 2.3.6 顺手对齐 eigh #1 的入口形态（逐字对照）

eigh #1（`raw_eigh/op_kernel__linalg_eigh.cpp` 末尾）：

```cpp
__global__ __aicore__ void linalg_eigh(GM_ADDR ..., GM_ADDR tiling) {
    if ASCEND_IS_AIC { return; }
    REGISTER_TILING_DEFAULT(LinalgEighTilingData);
    KernelLinalgEigh<DT_A, CASE_KEY> op;
    op.Init(...);
    op.Process();
}
```
——**没有 `GET_TILING_DATA`**。tiling 在 `Process` 里按需从 GM 读。

我方（`radius.cpp:2476-2483`）：

```cpp
    KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIV_1_0);   // ← §4(a)：tiling 模板编程下不生效，死门
    (void)workspace;                                      // ← 官方第 4 条已满足（无需 SetSysWorkspace）
    REGISTER_TILING_DEFAULT(RadiusTilingData);
    GET_TILING_DATA_WITH_STRUCT(RadiusTilingData, tiling_data, tiling);  // ← 3 µs 候选
    KernelRadius<DT_X, SMALL_US> op;
    op.Init(x, y, ptr_x, ptr_y, out);
    op.SetTiling(tiling_data);                            // ← 又拷一次进 td_ 并派生 15 个 args_ 字段
    op.Process();
```

**三个可删的点**：`KERNEL_TASK_TYPE_DEFAULT` 那行（死门，删了减字节不减时间，但省掉误解）、
`GET_TILING_DATA_WITH_STRUCT`、以及 `SetTiling(by-value)` 的第二次结构体拷贝。

#### 2.3.7 其余 Q1 条目的一句话结论

| 你的问题 | 结论 | 证据 |
|---|---|---|
| `SetScheduleMode` | **只在跨 AIC/AIV 协作时才用**，纯 Vector 臂**不要**用 | pinv `op_host/linalg_pinv.cpp:173-175`：只在 `SetBlockDim(launchCores)` 的 AIC 协作分支里跟一行 `SetScheduleMode(1)`；`…__48_…md` 实测我方 `SetScheduleMode(1)` 灾难性变慢 |
| 避免 `TPipe`/`Init` 成本 | 已做到 90%（无类内 TPipe），剩 `GET_TILING_DATA` 的内建 TBuf | §2.3.5 |
| workspace 处理 | **已最优**：`GetWorkspaceSizes(1)[0]=0` + `(void)workspace` | `op_host/radius.cpp:167`；eigh 也是 `=0U` |
| `KERNEL_TASK_TYPE_DEFAULT` | **死门**，tiling 模板编程下不生效；唯一通道是 `ASCENDC_TPL_KERNEL_TYPE_SEL` | 官方 `atlasascendc_api_07_0218.html`；pinv 用了 10 次 |
| 入口 `GET_TILING_DATA` vs `_WITH_STRUCT` | 两者走同一条"GM→栈拷贝"路，**换宏没用**；要改的是**不拷贝** | 官方原文见 §2.3.1；seu 8 字节 / eigh 0 字节 / GDUT 32 B DMA |
| 单函数内联小算子 | eigh 把**所有算法头文件 `#include` 在类体内部**（单 TU，全可内联） | `raw_eigh/op_kernel__linalg_eigh.cpp` |
| 零 `LocalTensor` 临时构造 / 静态 UB 偏移 | **已做到**：全 `constexpr` 字节偏移 + `static_assert(uEnd<=188*1024)` | `radius.cpp:1908-1941` |
| 编译期 shape 特化 | eigh `EighCase<CASE_KEY>`、xdInternet `constexpr kTiling`、seu 模板实参 | 三独立样本；⚠️ 但撞 §5.7"别硬编码 8 个 shape"，须保留通用回退 |

---

## 3. Q2 · 微秒级数据搬运 / 解交错 / 零 Gather

### 3.1 我方现状（解交错这一层已经是"造表 + `Gather`"）

`radius.cpp:1991-1993`：
```cpp
Gather(c0, raw, ix, 0u, nvu);      // ix = 字节偏移 e*(DD*4)
Gather(c1, raw, ix, 4u, nvu);
if (DD == 3) { Gather(c2, raw, ix, 8u, nvu); }
```
表由 8 个 `SetValue` 种子 + 3 轮 `Adds` 倍增造出（`:1962-1974`）。
`AGENTS.md` §0.1 已判："**造表 0.798 µs 是结构性的、删不掉**（`ix` 被 `Gather` 与 `GatherMask` 两处读）"。

### 3.2 ⭐ 他队的"零表"解交错：**固定 pattern `GatherMask`，不读 rsvdCnt**

jnu `tree_line_spatial.h:201-234`（`UpdateClosestRows`），逐字：

```cpp
    // ORDER_VALUE_INDEX stores tightly packed (float, uint32) pairs.
    // Fixed patterns 1/2 select their even/odd elements without indexed
    // loads or a reserved-count read; both outputs contain live rows.
    SetMaskCount();
    SetVectorMask<float, MaskMode::COUNTER>(live * 2);
    GatherMask(x, red, uint8_t(1), {1, 1, 8, 1});
    GatherMask(y, red, uint8_t(2), {1, 1, 8, 1});
    SetMaskNorm();
    ResetMask();
```

三点可迁移：

1. **固定 pattern**：`uint8_t(1)` = `0b01010101…` 取偶数槽，`uint8_t(2)` = `0b10101010…` 取奇数槽。
   **成对交错的 `(x,y)` / `(value,index)` 张量，用两条固定 pattern 就拆开了，不需要任何下标表。**
2. **`SetMaskCount()` + `SetVectorMask<float, MaskMode::COUNTER>(live*2)`**：让"有效长度"成为**运行期标量**，
   而**不读 `rsvdCnt`**。三步后 `SetMaskNorm(); ResetMask();` 复位。⇒ **这是"动态长度、零 V→S"的原语。**
3. 注释自己点明动机："**without indexed loads or a reserved-count read**"——
   即 jnu 也在逃同一件事：**每查询一次 V→S**。

> ⚠️ **对 DD=2，这可以直接删掉 `Gather` 与 `ix` 表**（x 在偶槽、y 在奇槽）。
> 但 `AGENTS.md` §0.5 第 1 条把"造表**换形态**"判死（"收益 ≈0 或未分离"）⇒ **本条只存档，不派活**
> （见第 7 节 D2）。真正该抄的是第 2 点的"免 rsvdCnt"心智，用在第 6 节 T2 上。

### 3.3 搬运原语的正确参数形态（pinv 是唯一合法样本）

**跨步取数/落数**（`op_kernel/linalg_pinv.cpp:46`，逐字）：
```cpp
DataCopyPad(matrix, input[offset],
    DataCopyExtParams{static_cast<uint16_t>(n), n * 4, 0, (pitch - n) / 8, 0},
    DataCopyPadExtParams<float>{false, 0, 0, 0});
```
字段序（官方 `DataCopyExtParams`）：`{blockCount, blockLen(字节), srcStride(块), dstStride(块), rsv}`。
⇒ `blockLen` 是**字节**，`srcStride/dstStride` 是**块（32 B）**，`srcStride` 用 `(pitch-n)/8` 表达行跨步。
回写同型（`:97`）：`DataCopyPad(result[offset], lowMatrix[n], DataCopyExtParams{uint16_t(n), n*4, (pitch-n)/8, 0, 0});`

**⚠️ 致命反模式**（`…__76_…md:66`，逐字自称实测）：
> **DMA 描述符数量教训**：DataCopyPad 每块 32B 槽抽列功能正确但性能灾难——
> "B=4096 每核 86 行×3 列=258 块 → **aiv_mte2 15.8µs、总 21.4µs**。
> **DMA 描述符数量是致命变量，必须 O(1)**，列抽取只能在 UB 内用向量做"。

⇒ **`blockCount` 必须是常数级**。我方 `DataCopyPad(g0, o0l, {1, nbytes, 0, 0, 0})`（`radius.cpp:2055`）
本身就是 O(1)，✓ 已对齐。

**一次 DMA 写两个输出/两段**（jnu `raw_sp/op_kernel__tree_line_spatial_index.h` 系列，
`TryStorePairedFloatResults`）：地址间距已知时，把两段同宽输出拼成一次块搬运。

**`Brcb` 每 8 lane 广播**（jnu `op_kernel__tree_line_spatial_index.h:170-172`，逐字）：
```cpp
Brcb(broadcast,       group,       uint8_t((live + 7) / 8), {1, 8});
Brcb(broadcast[512],  group[64],   uint8_t((live + 7) / 8), {1, 8});
Brcb(broadcast[1024], group[128],  uint8_t((live + 7) / 8), {1, 8});
```
一个 64 lane 值扩成 64×8 lane（每 8 lane 一份），**替代 8 次 `Duplicate`**。我方逐命中行写（`o0i` 一行 8 槽 = 8 个同值）正是这个形态。

**`Axpy` 累加乘标量**（jnu `RankSeparatingAxes:190-193`）：
```cpp
Muls(support, absoluteSegmentDirection[last], (mx[other] - mn[other]) * 0.5f, rankCount);
Axpy(support, absoluteSegmentDirection[other], (mx[last] - mn[last]) * 0.5f, rankCount);
```
`dst += src * scalar` 一条指令，**省掉一次中间张量**。我方全仓 0 处 `Axpy`。

---

## 4. Q3 · 低延迟向量流水线与 V→S 消除

### 4.1 这是 µs 四格的**结构性**成本，不是算术成本

`AGENTS.md` §0.1 早已定位："`GatherMask` 压实 → `rsvdCnt` 标量回读计数 → 逐命中标量取下标
⇒ **每查询一次 V→S**"，并写"真正未解的是「能不能把 V→S 从'每查询一次'降到'每批一次'」"。

`v1791` 已经删掉"逐命中标量取下标"（改成 `GatherMask` 直接落 `o1i`），**但 `rsvdCnt` 回读还在**。
逐字（`radius.cpp:2017-2041`）：

```cpp
        CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
        PipeBarrier<PIPE_V>();
        const uint32_t rowOff = (uint32_t)(q * kk);
        uint64_t selv = 0;
        GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
        PipeBarrier<PIPE_ALL>();                     // ← V→S 之后的整管屏障
        const int32_t wr = ((int64_t)selv < kk) ? (int32_t)selv : kki;
        if (wr > 0) {
            const int32_t wr8 = (wr + 7) & ~7;
            Duplicate(o0i[rowOff], (int32_t)qi, wr8);
            if (wr < wr8) {
                PipeBarrier<PIPE_ALL>();
                for (int32_t j = wr; j < wr8; ++j) {
                    o0i.SetValue(rowOff + (uint32_t)j, (int32_t)-1);
                    o1i.SetValue(rowOff + (uint32_t)j, (int32_t)-1);   // ← 逐槽标量写
                }
                PipeBarrier<PIPE_ALL>();
            }
            if (wr8 < kki) {
                Duplicate(o1i[rowOff + (uint32_t)wr8], (int32_t)-1, kki - wr8);
            }
        } else {
            Duplicate(o1i[rowOff], (int32_t)-1, kki);
        }
        PipeBarrier<PIPE_V>();
```

**每查询最多 3 道 `PipeBarrier<PIPE_ALL>` + 1 次 V→S + 1 次 S→V。**
其中**最关键的不是这些指令的价钱，是它们把循环串行化了**：
只要循环里有一个"V 算完 → 读到标量 `selv` → 再决定下一步"的依赖，
编译器就**不可能把相邻两个查询的向量链重叠展开**。这解释了
`v940` 机身"每查询硬价 ≈1240 cycle"这个与算术量无关的常数。

### 4.2 他队怎么逃：把 argmin/argmax 状态整体留在向量域

**NJPJI（`…__73_…md` 逐字要点，7 份独立实现之一）**：谓词 argmin 全程无标量
- 掩码由 `Muls(±1e30) → Maxs(0) → Mins(1)` 造，**不用 `Compare`/`Select`**；
- 下标用 `curIdx += p*(j−curIdx)`；
- ⚠️ 原文警示：**`curMin` 必须用向量 `Min` 更新，不能用 `curMin += p*(d2−curMin)`**——
  "当首条线段很远时 `ulp(curMin)≈0.5` 会把 d² 误差放大到 `δd≈0.5/(2d)`（实测 1.1e-3）"；
- 容差判据 `d2 < curMin − 1e-7·curMin`（只放 ≈1 ulp；再大就系统性偏移 `δd≈ε·d/2`）。

**jnu 的向量域 argmin + 首遇 tie-break**（`raw_sp/op_kernel__tree_line_spatial.h:224-231`，逐字）：
```cpp
      auto lt = red[128].ReinterpretCast<uint8_t>(), eq = red[160].ReinterpretCast<uint8_t>();
      Compare(lt, x, best, CMPMODE::LT, 64);
      Compare(eq, x, best, CMPMODE::EQ, 64);
      Min(y.ReinterpretCast<int32_t>(), z.ReinterpretCast<int32_t>(),
        bestArg.ReinterpretCast<int32_t>(), 64);       // 平局先取小下标
      Select(bestArg, lt, z, bestArg, SELMODE::VSEL_TENSOR_TENSOR_MODE, 64);
      Min(best, best, x, 64);
      Select(bestArg, eq, y, bestArg, SELMODE::VSEL_TENSOR_TENSOR_MODE, 64);
```
**`EQ → Min(下标)` = 向量域"首遇优先"**，完全不需要 `Sqrt`、不需要回读。

**一次 V→S 同时拿值+下标**（pinv `op_kernel/linalg_pinv.cpp:65-72`，逐字）：
```cpp
    SV();
    WholeReduceMax(red, prod, mask, 1, 1, 1, 8);
    VS();
    GetReduceRepeatMaxMinSpr<float>(best, pivotBits);
```
`WholeReduceMax` 的 `ORDER_VALUE_INDEX` 形态把 (值,下标) 打包成紧排对，
`GetReduceRepeatMaxMinSpr` **一次抽取两个标量**。⇒ 若一定要回读，**一次回读两个量**，别回读两次。

**ceprei 双上下文 reduce/compute 乒乓**（`…__73_…md`，`ProcessPreparedTilePoints` L601-641）：
`IssuePointCompute<1> → WaitAndUpdate<0> → FinishPointReduce<1> → IssuePointCompute<0> → …`
——用两组 `EVENT_ID0/1` 让"算第 i+1 块"与"收第 i 块"重叠。**这是我方逐查询循环缺的东西。**

**一行跨域同步**（pinv `op_kernel/linalg_pinv.cpp:26-27`，逐字）：
```cpp
__aicore__ inline void VS(){SetFlag<HardEvent::V_S>(0);WaitFlag<HardEvent::V_S>(0);}
__aicore__ inline void SV(){SetFlag<HardEvent::S_V>(0);WaitFlag<HardEvent::S_V>(0);}
```
以及 jnu 的 `Fence<HardEvent::V_S>()` / `<S_V>` / `<V_MTE3>` / `<MTE3_V>` / `<V_MTE2>`
（`raw_sp/op_kernel__tree_line_spatial.h` 多处）——**`Fence<>` 是最短写法**。
我方用的是 `PipeBarrier<PIPE_ALL>`（跨**所有**管道），范围比需要的宽一个量级。

### 4.3 代价律与禁用项

- 依赖链上的 op 价不是 1 cycle：`…__73_…md` 记 ceprei 实测
  > "A vector instruction costs about **1.3 core cycles per vector operand it touches**；
  > `dst += src0*src1`（四访问）beats separate mul+add（六访问）… from 22 instructions and
  > 61 operand accesses per pair to 18 and 53, a **13 percent** cut"

  ⚠️ **但 `MulAddDst` 融进 `d2` 是我方闭线**：`AGENTS.md` §0.2 "⛔ FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）"。
  **而 jnu 自己也是这么划界的**，逐字（`raw_sp/op_kernel__tree_line_spatial_index.h:218`）：
  > `// Only conservative candidate bounds use fused arithmetic; exact Q remains unchanged.`

  ⇒ 两条独立来源一致：**FMA 只能用在"保守界/筛子"上，不许用在最终精确值上。** 这把我方闭线**升格为铁律**。
- `PipeBarrier<PIPE_ALL>` 的**数量**已判廉价（`v836` 加 2904 道 ⇒ c4 +0.36%），
  所以别指望"删屏障"本身赚钱；**要赚的是删掉屏障背后的跨域依赖**（第 6 节 T2）。
- 73 cycle 的 GM 标量读才是 µs 格的真肉：`FACTS.md`/`OPLAW.md` 定 `GM 标量读 ≈73 cycle`、
  `UB 标量访问 7.4`、`掩码字扫描 15.5`（旧 `280/8.5/15` 全废）。
  gam 见第 6 节 T1：`RadiusLoadPoint` 每查询 2–3 次 GM 标量解引用。

---

## 5. Q4 · 大 shape 范式切换 / 空间索引与分块

### 5.1 战略结论（与 `AGENTS.md` §0.2 一致，此处给出代码级依据）

> ms 四格地板 `t0(40)+prep ≈ 15.9 µs`，只占现行 `tbest` 的 18.6%～49.1%
> ⇒ **ms 四格没有天花板，2× 只能靠换算法族**。
> 上届 eigh 前三名的"换族"是**按 shape 分档各用一套数值算法**（A=Sturm 二分 + 4 路打包 LU 逆迭代；
> B=`ExtendedFloat{h,m,l}` EFT；C=`CASE_KEY` 一格一实例），**不是靠调指令**。
> 本届 Radius 的对应物 = **空间索引**（唯一能给 ms 三格带来量级变化的东西）。

### 5.2 jnu 完整空间方案（同平台真实提交，844 行 `spatial.h` + 285 行 `spatial_index.h`）

#### (a) Morton 键：把 3 个 10-bit 坐标打成 1 个可排序的 uint32

`raw_sp/op_kernel__tree_line_spatial_index.h:20-34` —— 位展开用 4 轮 `ShiftLeft/Or/And`，
`n*2` 个 `uint16` 视图（一次处理两个 16 位）：
```cpp
    const uint32_t shifts[4] = {16, 8, 4, 2},
           masks[4] = {0x030000ffU, 0x0300f00fU, 0x030c30c3U, 0x09249249U};
    for (uint32_t phase = 0; phase < 4; ++phase) {
      ShiftLeft(shifted, bits, shifts[phase], n);
      Duplicate(bitsMask, masks[phase], n);
      PipeBarrier<PIPE_V>();
      Or (bits.ReinterpretCast<uint16_t>(), bits.ReinterpretCast<uint16_t>(),
          shifted.ReinterpretCast<uint16_t>(), n * 2);
      PipeBarrier<PIPE_V>();
      And(bits.ReinterpretCast<uint16_t>(), bits.ReinterpretCast<uint16_t>(),
          bitsMask.ReinterpretCast<uint16_t>(), n * 2);
      PipeBarrier<PIPE_V>();
    }
```

#### (b) ⭐ 用**浮点排序排整数**：`+0x00800000`

`raw_sp/op_kernel__tree_line_spatial_index.h:74`（逐字）：
```cpp
    Adds(code.ReinterpretCast<int32_t>(), code.ReinterpretCast<int32_t>(), int32_t(0x00800000), n);
```
morton 码是 30 位无符号数；`+2^23` 把它做成**正浮点数的位型**（指数段固定），
于是 **float 的全序 == 整数的全序**，可以直接喂给硬件浮点排序。
之后 `:84` 反解：`(bitsKey.GetValue(at) - 0x00800000U) >> cellShift` 得到 cell 号。

#### (c) 硬件 bitonic 排序 + 抽置换

`raw_sp/op_kernel__tree_line_spatial_index.h:105-116`（逐字）：
```cpp
    uint32_t aligned = (n + 7) / 8 * 8;
    if (aligned < k)
      Duplicate(keys[aligned], -3.402823466e38f, k - aligned);
    Fence<HardEvent::V_S>();
    for (uint32_t i = n; i < aligned; ++i)
      keys.SetValue(i, -3.402823466e38f);      // 填充槽排到最前
    Fence<HardEvent::S_V>();
    DeviceOffsets(idxf.ReinterpretCast<uint32_t>(), k, 1);
    Sort<float, true>(sortedPoints, keys, idxf.ReinterpretCast<uint32_t>(), scratch, k / 32);
    PipeBarrier<PIPE_V>();
    Extract(keys, order.ReinterpretCast<uint32_t>(), sortedPoints, k / 32);
```
- `Sort<float, true>(dst, key, idx, scratch, k/32)`：**按 32 元素一段的硬件 bitonic 排序**，
  携带下标一起搬；
- `Extract(keys, order, sortedPoints, k/32)` 抽出置换；
- 填充槽用 `-3.402823466e38f`（`-FLT_MAX`）⇒ **永远排在最前，不污染有效段**。

#### (d) cell 边界：标量二分 + 8 对齐补齐

`raw_sp/op_kernel__tree_line_spatial_index.h:79-98`（`FindCellEnds`）：
对已排序的 key 做 `region = (key-0x00800000) >> cellShift`，二分找每段终点，
写进 `endTmp.SetValue(cellCount++, low)`，尾部补 `n` 到 8 的倍数。

#### (e) ⭐ 6 轴 SAT 下界（这是"跳过"的依据）

`raw_sp/op_kernel__tree_line_spatial_index.h:176-200`（`RankSeparatingAxes`），逐字：
```cpp
    // Segment-box SAT axes: coordinate axes above, then D cross each
    // coordinate axis. Every plane gap divided by its normal length is a
    // lower bound on every point-to-segment distance in this point box.
    LocalTensor<float> delta[3] = {x, y, z};
    for (uint32_t axis = 0; axis < 3; ++axis)
      Adds(delta[axis], raw[axis * mp], -(mn[axis] + mx[axis]) * 0.5f, rankCount);
    auto support = x[mp], absoluteDirection = x[mp * 2];
    for (uint32_t axis = 0; axis < 3; ++axis) {
      uint32_t other = (axis + 1) % 3, last = (axis + 2) % 3;
      Mul(dot, delta[other], raw[(last + 3) * mp], rankCount);
      Mul(tmp, delta[last], raw[(other + 3) * mp], rankCount);
      Sub(dot, dot, tmp, rankCount);              // 盒中心到该平面的有符号距离（叉积）
      Abs(dot, dot, rankCount);
      Muls(support, absoluteSegmentDirection[last], (mx[other] - mn[other]) * 0.5f, rankCount);
      Axpy(support, absoluteSegmentDirection[other], (mx[last] - mn[last]) * 0.5f, rankCount);
      Sub(dot, dot, support, rankCount);          // 减盒子在该法向上的半宽
      Maxs(dot, dot, 0.0f, rankCount);
      Mul(dot, dot, dot, rankCount);
      Mul(dot, dot, perpendicularInverse[axis], rankCount);
      Max(key, key, dot, rankCount);              // 取 6 轴最大 = 最紧下界
    }
```
读法：**对 3 个坐标轴 + 3 个"坐标轴×段方向"的叉积平面，各算一个盒-平面间隙，
除以该法向长度 ⇒ 得"盒子内任何点到该段的距离"的一个下界；6 个下界取最大 ⇒ 最紧的下界。**
`m >= kSatMinimumSegmentCount` 才走 6 轴，否则退回便宜的 `RankProjection`（`:256-260`）。

> ⚠️ **对我方 Radius 有一个 jnu 没有的性质：`r`-剪枝是精确的。**
> jnu 做的是 kNN（要保证前 K 个最近），剪枝是启发式；Radius 是**半径查询**：
> 若某 cell 内所有点到该查询的距离下界 `> r`，则该 cell **一个命中都不会产生**，
> 跳过它**严格保持 first-K 扫描序语义**（不产出任何命中 ⇒ 不改变前 K 个命中的相对顺序）。
> ⇒ 这套剪枝对 Radius 是**无损**的，比 jnu 自己用更安全。这是 Q4 最重要的一句判断。

#### (f) 双谓词压缩（免 `Select`）

`raw_sp/op_kernel__tree_line_spatial_index.h:272-279`（`Compress`）：
```cpp
    auto maskA = red[128].ReinterpretCast<uint8_t>(), maskB = red[192].ReinterpretCast<uint8_t>();
    if (second) {
      CompareScalar(maskA, key, -threshold, CMPMODE::GE, mp);
      CompareScalar(maskB, key, firstScore, CMPMODE::LT, mp);
      And(maskA.ReinterpretCast<uint16_t>(), maskA.ReinterpretCast<uint16_t>(),
        maskB.ReinterpretCast<uint16_t>(), mp / 16);
    }
```
两条 `CompareScalar` 各出一张位掩码，**用 `uint16` 视图做 `And` 合成**（`mp/16` 个 16 位字），
免掉 `Select`+`Duplicate`。另外注意 `Muls(key, key, -1.0f)` 之后再 `GE -threshold`
——**取负 + Max 累加 = 一次 Min 归约**（因为 `Max` 的张量形态比 `MinScalar` 齐全）。

#### (g) 容量算术（决定这条线在判题机上到底能不能开）

`AGENTS.md` §0.3 的判题机分箱：c4 `n ∈ [16384, 24576)`、c5 `n ∈ [57344, 65536)`、c6 `n < 8192`，
ms 四格 `blockDim = 40`。
⇒ **每核点数**：c4 `410–614`，c5 `1434–1638`，c6 `< 205`。
jnu 的 UB 需求（`keepPoints = true`，因为**我方 workspace 必须为 0**）：

```
per point: 3 float 坐标 (12B) + 1 uint32 键 (4B) + 1 uint32 序 (4B) + 1 uint32 偏移 (4B) = 24 B
3 轴 Gather 临时: 3 × 4B = 12 B
⇒ ≈ 36 B/point
188 KB UB / 36 B ≈ 5350 points/core
```

**每核 410–1638 点，装得下**（c5 最紧也只用 1638×36 ≈ 58 KB，还有 130 KB 余量）。
⇒ **这条线在判题机上不存在容量障碍**；jnu 切到 workspace 只是为了它自己的 shape 更大。
（这解决了 `AGENTS.md` §0.2 那条"按空间重排点 + 4B 下标表 … c5 228–256 KB 必须分段/压缩"的顾虑——
**那份容量估算是按 `n` 全量塞 UB 算的，没除以 40 核。**）

#### (h) 轴选择判据（ceprei，用来判断我方现状对不对）

`…__73_…md` 记 ceprei `L142-144` 的判据：`corePointCount/2 > segmentsPerBatch_` ⇒ **点轴向量化**胜。
代我方数：c4 每核 410–614 点 ⇒ `205–307`；c5 `717–819`；而 c4/c5 的 `m` **未知**
（`AGENTS.md` §0.3 明写 c4/c5/c6 的 `m`、`k` 未测）。
⇒ **判据无法定论，但它给出了一条可测的门**：**下一步先把 c4/c5 的每核 `m` 量出来**，
`m/40 < points/2` 才能断言"点轴是对的、缺口在候选数"。若 `m/40 > 205`，则**我们的轴选错了**，
该改成段轴。这是 Q4 里唯一"先测再动"的前置项。

### 5.3 fp16 粗筛 + fp32 精算（gcw，用于 ms 三格）

`…__73_…md` 记 gcw `tree_tiny.h`：
- fp16 粗过滤（8 次 `WholeReduceMin<half>`）→ fp32 只精算 top-K；
- **前提条件：动态范围 < 2^24**，否则 fp16 粗筛会漏掉真最近邻；
  配套需要一个**幂 2 的 `coord_scale`** 把坐标压进 fp16 可表示区间。
- ⚠️ 反向证据：`AGENTS.md` §0.2 "⛔ fp16 打包（1e-3 判据贴边）" → **我方 fp16 打包已闭**。
  但 gcw 的用法不同：它是**筛子**不是**终值**，终值仍 fp32。**这是唯一可能复用 fp16 的形态**，
  且必须先证明判题数据的坐标动态范围 < 2^24。

### 5.4 带宽 / `workspace=0` 下借 `out` 当通信面

eigh #1 的做法（`raw_eigh/op_host__linalg_eigh.cpp` + `…__74_…md`）：
`context->GetWorkspaceSizes(1)[0] = 0U;` 之后，跨核通信**复用 output tensor**
（前提："最后全量覆盖 + fallback 组显式 `write_out` 开关"，见 `sync_74.md` R2-k75-3）。
另一条（`…__74_…md` §5.3）：**跨核广播必须双槽 `k%2` 轮换**（jnu 原话 "Two workspace rows prevent
a fast core from overwriting"，`sync_74.md` R2-k75-5）。
⇒ 我方 ms 三格若要跨核，只能用 `out` 当槽，且必须双槽 + `DataCacheCleanAndInvalid<…,DcciDst::CACHELINE_OUT>`。
**这是一个"能开但没开"的方向**（我方从未做跨核通信）。

---

## 6. Q5 · 与 `v1791-small-direct-gm` 的差异表：5 件硬手法

排序按 **（预期收益 ÷ 风险）**。全部满足：① 不在 `AGENTS.md` §0.5 闭线表内；② 有他队逐字样本；
③ 单变量可拆；④ 有反证条件。

---

### T1 · 查询点前置 DMA：把 `RadiusLoadPoint` 的 GM 标量解引用搬进 UB

**现状**（`radius.cpp:312-326`，`RadiusLoadPoint<DD,FP16>` 逐字）：
```cpp
template <int DD, bool FP16>
__aicore__ inline void RadiusLoadPoint(__gm__ uint8_t *base, int64_t j,
                                       float &c0, float &c1, float &c2) {
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        c0 = RadiusHalf2Float(p[0]);
        c1 = RadiusHalf2Float(p[1]);
        c2 = (DD == 3) ? RadiusHalf2Float(p[2]) : 0.0f;
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
        c0 = p[0];                                     // ← 每查询 2–3 次串行 GM 标量读
        c1 = p[1];
        c2 = (DD == 3) ? p[2] : 0.0f;
    }
}
```
调用点（`radius.cpp:2001`）：`RadiusLoadPoint<DD, FP16>(a.y, qi, yy0, yy1, yy2);` 后**立刻**
（`:2002`）`Adds(d2, c0, -yy0, al)` ⇒ 依赖链首尾相连，无软件流水空间。
（同一函数另有 5 处调用：`:375-378`、`:405`、`:1515`、`:1683`、`:1795` —— **全部是"每查询一次 GM 标量读"
的同一形态**，T1 的手法对它们都成立，但只有 `:2001` 在 µs 臂上。）

**成本**（`OPLAW.md` §2：GM 标量读 ≈73 cycle）：
`nq ≤ 16`，D=2 ⇒ `16×2×73 = 2336 cycle ≈ 1.37 µs`；D=3 ⇒ `3504 cycle ≈ 2.06 µs`。
c1 是 **8.320 µs**，c7 是 **8.930 µs** ⇒ **占 16–25%**，且完全串行在查询循环最前面。

**改法**：`y` 里同一核的 `nq` 条查询是**连续**的——`y[qi*DD + a]`，
`qi ∈ [qs0, qs1)` ⇒ 正好 `nq*DD ≤ 48` 个 float（≤192 B）连续。
在 `x` 的 DMA 之后、**在查询循环之前**发一次 DMA 到 UB：

```cpp
// T1: 查询点一次 DMA（32B 对齐下扩，避开"DataCopyPad 基址非 32B 对齐"闭线）
// 新增 constexpr（见 §8：UB 实际只用 127 232 / 192 512 B，余 63.8 KB）
constexpr uint32_t oQY = oO1 + 8192u;                  // 512 B 专用槽
// 1) 下扩到 8 float 边界，保证 GM 基址 32B 对齐
const int64_t  qBase = qs0 * DD;                       // 元素下标
const uint32_t qLead = (uint32_t)(qBase & 7);          // 前导 0..7 float
const uint32_t qCnt  = (uint32_t)(((nq * DD + qLead) + 7u) & ~7u);   // 8 的倍数
{
    GlobalTensor<float> gy;
    gy.SetGlobalBuffer(reinterpret_cast<__gm__ float *>(a.y) + (qBase - qLead), qCnt);
    LocalTensor<float> qy(TPosition::VECCALC, oQY, qCnt);
    DataCopy(qy, gy, qCnt);                            // 与 x DMA 并行隐藏
}
// 2) 循环内：UB 标量读（7.4 cycle）取代 GM 标量读（73 cycle）
const int32_t yb = (int32_t)(qLead + (uint32_t)(q * DD));
yy0 = qy.GetValue(yb);
yy1 = qy.GetValue(yb + 1);
if (DD == 3) { yy2 = qy.GetValue(yb + 2); }
```
（fp16 路径把 `LocalTensor<float>` 换成 `LocalTensor<half>`，`GetValue` 外包 `RadiusHalf2Float`。）

**为什么不是已闭的 `per-query GM DMA of hits`（v378）**：那条是**每查询一次 DMA**（nq 次 DMA）；
T1 是**整核一次 DMA**，且对象是**输入 y**，不是命中列表。

**预期收益**：`16×2×(73−7.4) ≈ 2100 cycle ≈ 1.23 µs`（D=2）/ `≈1.85 µs`（D=3）`[UNVERIFIED]`。
兑现率按 0.6 算 ⇒ c1 `−1.1 µs`（`8.32→7.2`，`1.62×→1.40×`）、c7 同量级、c2/c8 减半（`nq` 小）。
**均分 +1.5～+2.5。**

**反证条件**：若四格 `|Δ| < 0.2 µs` ⇒ GM 标量读已被编译器完全隐藏 ⇒ 本条永久关闭。

**撞线检查**：`AGENTS.md` §0.5 第 5 条闭的是"`DataCopyPad` **长度够但基址非 32 B 对齐**"。
T1 用 **32 B 对齐下扩 + 整 8 float 长度**，基址与长度都对齐 ⇒ **不撞**。
（必须先数一遍 `a.y` 是否 32 B 对齐：`y` 是输入 tensor 首地址，通常对齐；
但 `y + (qBase - qLead)` 的 `qBase-qLead` 是 8 的倍数 ⇒ 一定是 32 B 对齐，前提是 `y` 本身对齐。
**上机前用一次 `assert` 式 early-return 兜底**，与 `radius.cpp:1904` 现有的指针 32 B 检查同款。）

---

### T2 · 每查询 V→S 归零（把 `rsvdCnt` 回读整个删掉）

**现状**：见 §4.1 逐字。每查询 1 次 V→S（`selv`）+ 最多 3 道 `PipeBarrier<PIPE_ALL>` + 逐槽标量尾写。

**改法（三步，零新增 UB）**：

1. **`o1i` 整区预填一次**（`o0i` 已经在 `:1967` 做了）：
   ```cpp
   Duplicate(o0i, (int32_t)-1, tot);     // 已存在
   Duplicate(o1i, (int32_t)-1, tot);     // T2 新增：整核一次，nq*kk ≤ 1024 lane
   ```
   `GatherMask` 只写前 `selv` 槽 ⇒ 其余槽**天然保持 −1**，不需要回读就知道写到哪。

2. **`o0i` 用第二次 `GatherMask` 填，不用 `Duplicate+SetValue`**：
   把一个"全部等于 `qi`"的常量张量 `qq` 用**同一个掩码**压一遍即可：
   ```cpp
   LocalTensor<int32_t> qq(TPosition::VECCALC, oIX, NB);   // 复用已死掉的 ix 表区（8 KB，零新增）
   Duplicate(qq, (int32_t)qs0, nvu);                       // 循环前一次
   for (int64_t q = 0; q < nq; ++q) {
       ...
       CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al);
       PipeBarrier<PIPE_V>();                              // ← 全循环只剩 PIPE_V
       const uint32_t rowOff = (uint32_t)(q * kk);
       GatherMask(o1i[rowOff], ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv);
       GatherMask(o0i[rowOff], qq,  mk8.ReinterpretCast<uint32_t>(), true, nvu, {1,1,0,0}, selv2);
       Adds(qq, qq, (int32_t)1, nvu);                      // qq 全员 == qi+1
       PipeBarrier<PIPE_V>();
   }
   ```
   - `selv` / `selv2` **可声明为 `uint64_t` 但永不读**（`GatherMask` 的末参是引用，必须给一个左值）；
     只要不读，编译器就不必等那个 V→S。
   - `qq` 落在 `oIX`：**已用 grep 逐行核实**——`:1994`（`Gather` 之后那道 `PipeBarrier<PIPE_V>`）到
     `:2061` 之间，`oIX` 段（`ix` / `ixs`）**零引用**，只有 `ixi`（在**另一个**基址 `oIXI = oIX + 8192u`）
     在 `:2021` 被 `GatherMask` 读 ⇒ 复用 `oIX` 不会碰 `ixi`。
     `oIX` 容量 `NB = 2048` lane ≥ `nvu` ✓，8 KB 整块可用。
     （若按 §8 给 `qy`/`qq` 各开专用槽，则 `qq` 也不必修 `oIX`——两种都行。）
   - **不需要 `if (wr>0)` 分支、不需要 `wr8` 对齐、不需要逐槽 `SetValue`、不需要第三个
     `Duplicate(o1i[wr8], -1, kki-wr8)`。**
   - `GatherMask` 的 `kk` 上限保证：`selv ≤ nvu`，而 `rowOff + nvu` 最坏 = `15*64 + 2048 = 3008 < 3072`
     ⇒ **`o1i` 现有的 2048 槽"安全防超写区"正好吃下，零 UB 增长。**

3. **`PipeBarrier<PIPE_ALL>` → `PipeBarrier<PIPE_V>`**：整个循环不再跨 S 域，`PIPE_ALL` 失去理由。

**收益机制（这才是重点）**：删掉 V→S 之后，循环体内**不再有"V 结果 → 标量决策 → 下一步"的环**，
编译器可以把 `q` 与 `q+1` 的向量链**重叠展开**（正如 ceprei 的双上下文乒乓）。
`AGENTS.md` §0.1 说"每查询硬价 ≈1240 cycle"——**这个数的来源就是那条串行环**。
⇒ 预期 **每查询 −300～−800 cycle** `[UNVERIFIED]`，`nq=16` ⇒ `−0.2～−0.5 µs`；
**若编译器真的做到两级重叠，可能 −1 µs 以上。**

**T2 唯一的一条 API 行为假设（必须显式承认）**：
`GatherMask` 把 `selv` 个元素压实到 `dst[0..selv)` 时，**是否只写这 `selv` 个槽**、
还是会按 32 B（8 lane）粒度把尾部 `[selv, 向上取整 8)` 也写掉（写旧值/垃圾）？
- 若**只写** `selv` 个 ⇒ 预填的 `-1` 存活 ⇒ T2 成立，且原代码 L2027-2034 的那段尾部标量写
  **本来就只是为了补 `o1i` 没预填 + `Duplicate` 多写了 `wr8` 那一截**，一并删掉；
- 若**按 8 lane 写** ⇒ 尾部会脏 ⇒ 必须保留一段极小的收尾（或在 `GatherMask` 后补
  `Duplicate(o0i[rowOff+wr8-8+…], -1, …)`，但那就又需要 `selv`）。

**这条假设可以在本机否证**：`build\_suite_vec.py` 的 29 个用例逐槽比 golden，
`(-1,-1)` 空槽契约只要错一格就红 ⇒ **T2 上机前先在本地跑 `_suite_vec` 就能定论，不用花判题额度。**
（这是本报告 5 条里**唯一**能在无 NPU 环境下完整验证正确性的一条。）

**反证条件**：c1 改善 `< 0.2 µs` 且 c2（最灵敏窗口计）不同向 ⇒ 本条关闭。

**撞线检查**：
- "tensor-count `GatherMask`"（闭）—— 那是指**用张量提供计数**的重载；T2 用的是
  `reduceMode=true` + 张量掩码 + 常量 `nvu`，与 v1791 现有的 `GatherMask` **同一个重载**，只多了一次同签名调用 ⇒ 不撞。
- "空槽预填"（v649/v650 闭）—— 那两条是**GM 输出**预填 + 写端标量 GM 存，在 ms 三格上判负。
  T2 的预填是 **UB 内一条 `Duplicate`**，且它不是独立优化而是 **V→S 消除的使能条件** ⇒ 不同物。
  **必须在 `NOTES.md` 里逐字写清这个区别**，否则会被判为复开闭线。
- "`PipeBarrier<PIPE_ALL>`→flags"（闭，0.08）—— 那条换的是**语法形态**；T2 换的是**依赖域**
  （因为不再有跨域需求，同步本身可以降级）。两者不是同一件事，但**共同点是都要求先证明"域真的不需要"**。

---

### T3 · tiling 读取：一次 32/48 B DMA 或零拷贝直读（官方点名的 µs 级开销）

见 §2.3 全部。落地形态二选一：

**T3-a（GDUT 式，最安全）**：一次 `DataCopyPad` 48 B → UB，`MTE2_S` 一次等待，`__ubuf__` 直读字段。
**T3-b（eigh 式，最激进）**：`REGISTER_TILING_DEFAULT(T)` 保留注册，但**删掉 `GET_TILING_DATA_WITH_STRUCT`**，
kernel 里直接 `__gm__ RadiusTilingData* tp = reinterpret_cast<__gm__ RadiusTilingData*>(tiling);`
按需读字段。零 UB、零 DMA、只付一次 64 B cacheline miss（GP 结构 48 B 落在同一行）。

**额外收益（官方第 3 条）**：删除 `GET_TILING_DATA` 就删掉了 kernel 函数作用域内的 `TPipe`/`TBuf` 构造，
`KernelRadius` 的 `args_`/`td_` 重新获得常量折叠机会（官方自称 `−17%` 总时长、`scalar_time` 21%→17%）。

**同时可删**：`SetTiling(const RadiusTilingData&)` 的按值拷贝 + 15 个 `args_` 派生
⇒ 改成 `SetTiling(const __gm__ RadiusTilingData* tp)` 按需读。

**反证条件**（写死）：四格 **全部** `|Δ| < 0.15 µs` ⇒ `3.0 µs` 的 `[DOC]` 读数没迁移到我方
（可能 sb/GDUT 的平台/版本不同，或那是 `msOpProf` 的**管道归因**而非墙钟）⇒
**T3 永久关闭，并把 `t0 ≈ 3.47 + 0.081·B` 这个反推写进 `FACTS.md` 作为"固定项不是 tiling"的结论。**

---

### T4 · ms 三格换族：Morton cell + 6 轴 SAT 下界剪枝（`r`-剪枝精确）

见 §5.2 全部。落地要点：

- `keepPoints = true`（workspace 必须 0）⇒ 点序/坐标/键全在 UB，容量核算见 §5.2(g)：**c5 最紧 58 KB/188 KB**；
- 建索引：`BuildMortonKeys`（4 轮位展开）+ `Sort<float,true>` + `Extract` + `FindCellEnds`；
- 遍历：对每个查询，按 cell 的 SAT 下界 `> r` 整格跳过；否则进该 cell 做逐点精算；
- **`r`-剪枝对 Radius 是严格无损的**（不产生命中的 cell 跳过 ⇒ first-K 语义不变）——这是本条的立论基石；
- 段轴/点轴选择：先测 c4/c5 每核 `m`，再用 ceprei 判据 `corePointCount/2 > segmentsPerBatch`。

**预期收益** `[UNVERIFIED]`：若 c4/c5 的 cell 跳过率 ≥ 70%（稀疏判题数据下应可达），
c4 `551.7 → ~170 µs`、c5 `222.5 → ~70 µs` ⇒ 单格 `13.81× → 4.2×` / `13.38× → 4.1×` ⇒ **均分 +3～+4**。
若跳过率 < 30%（点填满空间 + r 大），收益 ≈0，**还要倒赔建索引的 O(n log n)**。

**强制门（必须先做，不许直接发炮）**：
1. 插桩统计**每核平均跳过 cell 比例**与**候选点数/查询**；`AGENTS.md` §9 第 20 条要求 `bn=40` 全绿 + 每核执行计数。
2. **跳过率 < 50% 就不许发炮**——这是本条的预登记判据，写进 `NOTES.md`。
3. 三密度 A/B（`r ∈ {0.1, 0.126, 2.0}`，`AGENTS.md` §0 第 4 条）。

**撞线检查**：`AGENTS.md` §0.2 说"空间索引**整族**没闭"，只闭了三种具体实现：
**块级** AABB 预筛（跳过率恒 0.000）、**一维** F2 桶、**标量** qgrid。
T4 是**点级 Morton 自适应 cell + 6 轴 SAT**，与那三种形态都不同；
且"块级 AABB 跳过率 0.000"的原因是**在均匀网格上做块盒**，而 T4 的 cell 由**实际点分布的 Morton 序**产生
（密度自适应）⇒ **必须先复现"跳过率 > 50%"才允许把它当成"不是已闭的第四种实现"**。
这一句必须在 `NOTES.md` 里写死，否则会被复核判为复开。

---

### T5 · 取值侧三条免费原语（`Brcb` / 双谓词 `And` / `Axpy`）

- **`Brcb`**：`Brcb(bcast, src, (live+7)/8, {1,8})` —— 一个 64 lane 值扩成 64×8 lane，
  每 8 lane 一份。**我方逐命中 8 槽同值写（`Duplicate(o0i[rowOff], qi, wr8)`）正是这个形态**，
  在 T2 里被第二次 `GatherMask` 取代，但 ms 三格的 `RadiusCellGroup` 仍可直接用 `Brcb` 省掉 8 次 `Duplicate`。
- **双谓词 `And`**：`CompareScalar` ×2 + `And(uint16 视图, mp/16)` 替代 `Select`。
  我方 `RadiusCellExact` 的"多条件过滤"可省掉中间 `Duplicate` + `Select`。
- **`Axpy(dst, src, scalar, n)`** = `dst += src*scalar` 一条指令。我方全仓 **0 处**。
  凡"累加 × 标量"都能用（例如 `Adds(tt, c1, -yy1, al)` 之后紧接 `Add(d2,d2,tt,al)` 里的标量部分）。
  ⚠️ **不许用于 `d2` 的最终值**（FMA 单次舍入 ⇒ 闭线，jnu `:218` 也这么划界）。

**预期收益** `[UNVERIFIED]`：每条 1–3 cycle × 执行次数。**单独不够 +0.5 均分**，
⇒ **只作为 T2/T4 的配套，不单独立项。**

---

### 6.6 五条的中文速查表

| # | 手法 | 一句话 | 目标格 | 预期 | 风险 | 证据 |
|---|---|---|---|---|---|---|
| **T1** | 查询点前置 DMA | `RadiusLoadPoint` 的 2–3 次 GM 标量读 → 1 次整核 DMA + UB 读 | 四格 µs | −1.0～−1.9 µs | 低 | `74/73` 号 + `OPLAW` 73 cycle |
| **T2** | V→S 归零 | 删 `rsvdCnt` 回读；`o1i` 整区预填 + 二次 `GatherMask` 填 `o0i` | 四格 µs | −0.2～−1.0 µs（可能更多，靠编译器重叠） | 中 | jnu 固定 pattern + NJPJI 向量域 argmin |
| **T3** | 免拷贝 tiling | `GET_TILING_DATA_WITH_STRUCT` → 一次 DMA / 零拷贝直读 | 四格 µs | −0.5～−3.0 µs | 中（`[DOC]` 级） | 官方"µs 级别" + GDUT 3µs + eigh 零拷贝 |
| **T4** | Morton+SAT 换族 | 按 cell 下界 `> r` 整格跳过（**精确**） | ms 三格 | c4/c5 各 2–3× | 高（跳不到就赔） | jnu `spatial_index.h` 全函数 |
| **T5** | 三条原语 | `Brcb` / 双谓词 `And` / `Axpy` | 配套 | 小 | 低 | jnu / pinv |

---

## 7. 不要再做的（撞闭线，附闭线条目）

| 候选 | 为什么诱人 | 撞哪条闭线 | 处置 |
|---|---|---|---|
| **D1** `MulAddDst` 融进 `d2`（省 13% 向量 op） | ceprei 自称实测 −13% | §0.2 ⛔ "FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）" | **禁**。且 jnu `:218` 逐字印证："Only conservative candidate bounds use fused arithmetic; exact Q remains unchanged." |
| **D2** 用固定 pattern `GatherMask` 删掉 `ix` 表（DD=2） | 省一条 `Gather` + 半张表（≈0.4 µs） | §0.5 第 1 条 "造表**换形态**（倍长/向量化/换域）收益 ≈0 或未分离 ⇒ 别再为压造表次数花额度" | **存档不派活**。但 T2 里"固定 pattern 免 rsvdCnt"的**心智**要抄。 |
| **D3** `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)` | 官方 §4(f) 说纯 Vector 算子会被"混合启动"白起 Cube 核 | §0.5 第 2 条 "`AIV_ONLY` 零（`v983-kt` 8/8 Pass，c1 −0.01 / c7 +0.07 / c8 +0.09 全在噪声内）"；且 §4(d) 本地门禁对该宏**零校验力** | **禁**。旁证：冠军 eigh #1 **根本没用**这个宏，靠 `if ASCEND_IS_AIC { return; }`。 |
| **D4** 改 `blockDim`（含 µs 四格 20→8/12） | §0.5 说"8–12 从未扫过" | §0.5 第 2 条 blockDim 四扫已做 + `v1702-bd20all` 显示 ms 40 块是对的 | **禁**（除非 T3 落地后**重新标定**——§0.5 明写"机身改写之后必须重新标定 B"，那时这是 T3 的配套而不是独立项） |
| **D5** `--cce-no-dcache-flush`（DCI 减尾开销） | 官方"优先级高" | 官方原文限 **Ascend 950PR&950DT**；且编译选项在 `CMakeLists.txt` 里，**不在 4 个上传文件内** | **不可用** |
| **D6** MIX_AIC_1_2 + `SetBlockDim(paired/2)` | pinv `:270,282` 真机样本 | 需要 cube 参与；我方纯 Vector；且 §0.5 闭线 2 | **不可用**（但"1 block = 1 AIC + 2 AIV ⇒ blockDim 除以 2"这条事实要记住，用于**解读** ms 四格 40 块） |

---

## 8. 落地顺序与预登记判据（给 lead 的排期建议）

**必须串行的理由**：T1/T2/T3 都改 `RadiusSmallDirect` 的同一段（`radius.cpp:1889-2061`），
且都会移动 UB 布局 ⇒ 按 `AGENTS.md` §5.5「加代码会惩罚你没碰的 shape」，**必须一发一变量，且与同夜基线逐格比**。

| 序 | 包（建议编号） | 唯一变量 | 立即反证条件 | 预期均分 |
|---|---|---|---|---|
| 1 | `v1921-ytile` | T1（`oIX` 复用 + 32 B 下扩 DMA） | 四格 `\|Δ\| < 0.2 µs` | +1.5～+2.5 |
| 2 | `v1922-novs` | T2（`o1i` 预填 + 二次 `GatherMask` + `PIPE_ALL→PIPE_V`） | c1 `< 0.2 µs` 且 c2 不同向 | +1.0～+3.0 |
| 3 | `v1923-notiling` | T3-a（GDUT `ReadTiling`） | 四格全部 `< 0.15 µs` | +3～+8 |
| 4 | `v1924-morton`（**先跑插桩包**） | 只加跳过率统计，不改行为 | 跳过率 `< 50%` ⇒ 不进入第 5 步 | 0（诊断） |
| 5 | `v1925-morton` | T4（cell + SAT 剪枝） | 跳过率 ≥ 50% 才发 | +3～+4 |

**T1/T2 的 UB 冲突不存在——我原来的顾虑是算错了。**
`radius.cpp:1909-1925` 的静态布局逐项累加：

```
oMK 0 → oC0 256 → oC1 8448 → oC2 16640 → oD2 24832 → oTT 33024 → oIX 41216
→ oIXI 49408 → oRAW 57600 → oRAWH 82176 → oO0I 94464 → oO1I 98560
→ oO0 110848 → oO1 119040 → uEnd 127232
预算 188*1024 = 192512  ⇒  空闲 65280 B = 63.8 KB
```

（源码注释写"峰值 120 KB <= 188 KB"，与上式一致。）
⇒ **给 `qy` 单独开 512 B 完全无痛**：在 `oO1 + 8192u` 处加 `constexpr uint32_t oQY = oO1 + 8192u;`
并把 `uEnd` 改成 `oQY + 512u`（→ 127744 B，仍余 63.3 KB）。
⇒ **T1 不必复用 `oIX`**，T2 的 `qq` 也不必抢位置。
**两个都发、各自独立、互不打架。** 这同时说明 ms 三格的 T4（Morton：每核最紧 58 KB）也装得下。

⚠️ 但仍有一条真约束：`oQY` 的 512 B 只够 `nq*DD ≤ 128` float；
`nq ≤ 16`、`DD ≤ 3` ⇒ 最多 48 float = 192 B ✓，**含 fp16 路径**（fp16 的 y 也按 `half` 读，
`RadiusLoadPoint` 里已有 `RadiusHalf2Float`，T1 只需把 DMA 落点声明成 `LocalTensor<half>`
并按 `(yb, yb+1, yb+2)` 三处各做一次 `RadiusHalf2Float(qyH.GetValue(...))`——
**仍是 UB 标量读 7.4 cycle，不退回 GM**）。

---

## 9. 本轮没能做、必须留给有 NPU 的环境

1. **`t0` 三点只有两个真空核点** ⇒ `0.0812 µs/块` 是我从两个点反推的；
   第三个点必须是**真空核**的 `B=40`（不是 c3 那个含 payload 的 12.357）。这是 T3 定价的地基，值得一炮诊断。
2. **c4/c5/c6 的 `m`、`k` 仍未测**（`AGENTS.md` §0.3 明写）⇒ T4 的轴选择判据（ceprei `L142-144`）**无法定论**，
   必须先量每核 `m`。
3. **`msOpProf` 的 `aiv_scalar` 是管道归因，不是墙钟** ⇒ `3.0 µs` 到底有多少进关键路径，只有实测能答。
4. 全部本地门禁（`_suite_vec.py` 29 用例 / hostsim / shim）**不实现**：
   AICore 禁 `unsigned↔float`、`o0` 32 B 写粒度、`tiling_key_*.h` 内容校验、UB 溢出真实行为。
   ⇒ 本报告所有代码片段**必须在真机编一次**才算数。
