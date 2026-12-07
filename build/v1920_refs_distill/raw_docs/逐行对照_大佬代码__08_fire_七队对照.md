# 08 · fire_candidate_decode 七队对照（含我方）

> 读的范围（真实）：
> - **全文**：`xju_aodebiao`(74) · `nju_beyond-attention`(70) · `whu_hyosungsink`(197)
> - **重点段**：`GDUT_op-jjj`(582，读了 Gather/packGather 决策段 240-360) · `ceprei_Tnx`(941，读了头部策略注释与类骨架)
> - **只看结构**：`xjtu_delicate02`(269) · `NJPJI_NJPJI_ELEC`(263)（`if constexpr (TILE==...)` 分派，无量化注释）
> - **补读（09:40）**：`snnu_To_the_distant_horizon`(1269) 的头部 + `Init`/`Process`/常量段
>
> ⚠️ **重要更正**：`snnu` 的 fire **是我方代码**（此前按"与我方 1886 行版本相似度 0.165"判为外部实现，判错了）。
> 补读确认：它是我方 fire 的**完全重写版**（v67+），注释里直接引用「R7 逐字相同」
> 「旧版中大档」「事故⑦」「交接文档 §U1」。相似度低是因为**中大档 800 行被整体重写**，
> 只有小档那段逐字相同。
> ⇒ **swiglu / fire / pinv 三份在 `snnu` 目录里的，全是我方自己的代码，且都比本地新。**

---

## 0. 一句话结论

**fire 这道题的胜负手是"每核候选数"，而所有强队都把它做成了编译期参数。**
kernel 行数 70~941，没有一份超过 1000 行；我方 1886 行是全场最长，
却把候选数留在**运行期**（`SMALL_CASE_CAND` 阈值 + 标量 for 循环）。

---

## 1. 分派表（每队一个 5 列的对照）

| 队 | kernel 行 | 分派方式 | 路径数 | `PIPE_ALL` |
|---|---|---|---|---|
| nju_beyond-attention | **70** | 9 个头 + `REUSE`(十六进制 key) | 6 大类 | 1（收尾） |
| xju_aodebiao | **74** | 单一实现，`CreateVecIndex`+`Gather` | 1 | **0** |
| whu_hyosungsink | 197 | `PATH` 0~66，每路径一个类 | **60+** | 0 |
| xjtu_delicate02 | 269 | `TILE` 模板 + `if constexpr` | ~10 | 3 |
| NJPJI_NJPJI_ELEC | 263 | `if constexpr (IsSameType<Tf,float>)` + TILE | ~6 | 4 |
| GDUT_op-jjj | 582 | `<DT, USE_PAD, SCALAR_ONLY, BATCH_SPLIT>` | 4×2×2 | **2** |
| ceprei_Tnx | 941 | 单类 `...Col` + 头部策略注释 | 少 | 9（已收窄） |
| **我方** | **1886** | 运行时 `if` + `SMALL_CASE_CAND` 阈值 | 1 | 31（4 处在循环内） |

★ **行数与分数没有正相关**。70 行的 nju 和 197 行的 whu 都在做和 941 行 ceprei 一样的事：
**把候选数、dtype、tile 大小全部变成模板参数，让每个 case 走进一条无分支的直线代码。**

---

## 2. nju_beyond-attention：70 行调度壳（最极端的"薄 kernel"）

`op_kernel/fire_candidate_decode_fusion.cpp` 全文就是一个 `__global__` + 一次 `if constexpr` 链：

```cpp
template <typename DT_RAW_PRED, uint32_t REUSE>
__global__ __aicore__ void fire_candidate_decode_fusion(...) {
    if (FireDispatchSkipBlock<REUSE>()) return;              // ← 空核立刻退出, 不读任何元数据
    AscendC::InitSocState();
    REGISTER_TILING_DEFAULT(FireFrameTilingData);
    REGISTER_TILING_FOR_TILINGKEY(
        "(TILING_KEY_VAR == 16128) || (TILING_KEY_VAR == 16129) || (TILING_KEY_VAR == 16384) || "
        "(TILING_KEY_VAR == 16385) || (TILING_KEY_VAR == 18432) || (TILING_KEY_VAR == 18433)",
        FireFrameTilingData);                                // ← ★ 按 key 注册不同 tiling 结构体
    if constexpr (REUSE == 0xb240U) { FireDispatchWhole<...>(...); }
    else if constexpr (REUSE == 0xb500U || REUSE == 0xb501U) { FireDispatchPairs<...>(...); }
    ...
}
```

**两个机制**：
1. **`REGISTER_TILING_FOR_TILINGKEY("(TILING_KEY_VAR == ...) || ...", Struct)`** ——
   官方宏接受一个**字符串形式的布尔表达式**，用来**按 key 绑定不同的 tiling 结构体**。
   同一份源码在不同 key 下可以用不同的 `TilingData` 布局，**这是 ceprei "key=形状" 的官方版**。
2. **`REUSE` 用十六进制魔数**（`0xb240` / `0xb500` / `0xb602`）而不是 0/1/2 ——
   因为这些值**就是 tiling key**，写 hex 是为了和 key 表对齐、便于 grep。

策略本身在 9 个头里：`fire_indices.h`（索引）/ `fire_generic.h`（通用）/
`fire_frame.h`（帧调度）/ `fire_pairs.h`（成对）/ `fire_small.h`（小）/ `fire_half_pairs.h`（fp16 成对）/
`fire_a2_rows.h` / `fire_a2_pairs.h`（A2 面板行/对）/ `fire_dispatch.h`（调度）。
**按"算法结构"拆文件，不按"shape"拆** —— 与我方单文件 1886 行正相反。

---

## 3. whu_hyosungsink：候选数全部从 `GetBlockNum()` 反推

这是 fire 这道题最关键的技巧，`op_kernel/fire_candidate_decode_fusion.cpp:45-98`：

```cpp
} else if constexpr (PATH == 65) {
    constexpr uint32_t Rows = CandidateMediumRows;
    const uint64_t bound = uint64_t(GetBlockNum()) * Rows;
    const uint32_t candidates = uint32_t(uint64_t(1) << (63 - ScalarCountLeadingZero(bound)));  // ← 向上取 2 的幂
    const uint32_t begin = uint32_t(GetBlockIdx()) * Rows;
    const uint32_t count = candidates - begin < Rows ? candidates - begin : Rows;
    SingleGroupMediumCandidateDecode<DT_RAW_PRED, Rows*4, true> op;
    op.Run(raw_pred, priors, decoded, candidates, begin, count);
} else if constexpr (PATH == 34 || PATH == 35) {
    const uint32_t candidates = uint32_t(GetBlockNum()) * 256 + (PATH == 35 ? 1 : 0);   // ← +1 = 尾块
    ...
} else if constexpr (PATH >= 45 && PATH <= 50) {
    constexpr uint32_t Batch = PATH - 42;
    const uint32_t candidates = (GetBlockNum() / Batch - 1) * 8 + 1;                   // ← 凑奇数尾
}
```

**三个可直接抄的点**：
1. **`1 << (63 - ScalarCountLeadingZero(bound))` = 向上取到 2 的幂**。
   候选数变成 2 的幂后，`/ candidates`、`% candidates`、以及各种 index 乘法都能变成**移位**。
   运算代价从除法（~20 cycle）降到移位（1 cycle），而 fire 的 index 运算每候选点要做几十次。
2. **候选数由核数反推，不读 tiling**。host 已经按核数算过一遍，kernel 用同一个公式重算即可
   ⇒ **省掉一次 tiling 结构体读取**（小 case 上是 μs 级）。
3. **`+1` 的尾块变体**（PATH 35 / 40–43 的 `Tail`）：候选数不是 Batch 的整数倍时，
   用 `candidates = cores*256 + 1` 让**最后一个核多处理 1 个**，避免单独的收尾分支。
   `constexpr bool Tail = PATH >= 40; constexpr uint32_t Key = Tail ? PATH - 4 : PATH;` ——
   **同一个策略，Tail 与否编译成两个实例**。

并且它用 `PairedBatchCandidateDecode<DT, 256, false, false, true, true, true, true>` —— **8 个模板参数**。
`<256/320, 是否paired, 是否..., ...>` 逐一控制内存布局、是否成对、是否预取。
★ 这与 shu 的 `GatedRows16<HalfRowStride>`、cuhksz 的 `KernelDirectCube<6 bool>` 是同一个套路：
**"用模板参数写配置"，而不是"用 if 写分支"**。

---

## 4. GDUT_op-jjj：Gather vs 标量 pack 的实测阈值 = 16 个候选

这一段直接回答了我方 fire 的核心争议（我方因为"Gather 建表 18μs"而彻底放弃 Gather）。

`op_kernel/fire_candidate_decode_fusion.cpp:240-306`：

```cpp
// 表长 5*L，另加 8 项余量覆盖尾块 Gather 的向上取整
// 上表是标量写、之后由向量 Gather 读，必须跨 pipe 同步一次；
AscendC::PipeBarrier<PIPE_ALL>();
...
// 每核候选数 >= 16 时用 Gather 重排：向量建表约 1230 cycle，标量 pack 约 ...
// R10-P2：pad 实例的 packGather 恒为真（blockFactor>=512 ⇒ 每核 >=465），
if constexpr (USE_PAD) {
    packGather_ = false;                    // ← pad 实例另有更快的路
} else if (SCALAR_ONLY) {
    packGather_ = false;
} else {
    packGather_ = (end_ - start_) >= 16;    // ★ 阈值 = 16 个候选
}
```

**关键数字**：**向量建表约 1230 cycle**（≈0.7μs @1.8GHz）。
我方记录的"Gather 固定开销 18μs"比这个数大 **25 倍**——说明我方的 18μs 不是 Gather 本身，
而是**建表方式**（我方建 3 张表 1536 项）。GDUT 是"表长 5*L + 8 项余量"，
L 就是每核候选数（≤ 每核几百），**表随候选数线性增长而不是固定 1536 项**。

★ 又一处印证：**"某个 API 太慢"的结论必须附上"多大规模、怎么用的"**，
否则会把"我的用法慢"错记成"这个 API 慢"（`R4` G 类案例的典型）。

GDUT 的 `GatherRaw`（`:341-355`）：

```cpp
if constexpr (sizeof(DT_RAW_PRED) == 4) {
    AscendC::Gather(dst, raw, offsets, 0, count);          // fp32 直接 Gather
} else {
    AscendC::Gather(rawField, raw, offsets, 0, count);     // fp16 先 Gather 成 half
}                                                          // 再 Cast 到 fp32
```

**fp16 输入先 Gather 再 Cast**，不是先 Cast 全部再 Gather —— 这一步省掉"把整个 raw 转 fp32"的 2 倍 UB 与指令。
★ 我方 `ComputeScalarF32` 是"逐点 GetValue + 手算 fp16→fp32"，正好相反。

---

## 5. ceprei_Tnx：把收尾的 `PIPE_ALL` 收窄成 `PIPE_MTE3`

文件头第 29 行原文：

```
1. 收尾的 PipeBarrier<PIPE_ALL> 收窄成 PipeBarrier<PIPE_MTE3>。
```

这与我方 fire 项目 10-11 的实测结论**互相印证**：
`PIPE_ALL` → 窄管道屏障是**安全的**，而 `PIPE_ALL` → `SetFlag/WaitFlag` 硬事件对是**危险的**
（我方 v60/v61/v62/v75 四次证伪，v61 直接死锁；v137 在 swiglu 上又一次 WA 100%）。

★ 所以 fire/swiglu 的屏障降级有**三档**，不是两档：

| 降级 | 安全性 | 证据 |
|---|---|---|
| `PIPE_ALL` → `PipeBarrier<PIPE_MTE3>`（窄化） | **安全，有收益** | ceprei fire 头注释；我方 v40 实测 |
| `PIPE_ALL` → `PipeBarrier<PIPE_V>`（同管道） | 安全（本来就只需等同管道） | 多队通用 |
| `PIPE_ALL` → `SetFlag/WaitFlag`（硬事件对） | **在有 TQue 的 kernel 里会撞事件 ID** | 我方 v61 死锁 / v137 WA 100% / snnu v137 判死 |

---

## 6. 与我方的差距（fire）

| # | 差距 | 我方 | 他们 |
|---|---|---|---|
| 1 | 候选数 | 运行期 `SMALL_CASE_CAND=1024` 阈值 + 标量 for | **编译期模板参数**（`TILE` / `Rows` / `Batch`） |
| 2 | 候选数来源 | 读 tiling 结构体 | **由 `GetBlockNum()` 反推**（whu） |
| 3 | 候选数取整 | 无 | **向上取 2 的幂**（`1<<(63-clz)`），除法变移位 |
| 4 | 尾块 | 单独分支 | `+1` 变体，编译成两个实例（whu Tail） |
| 5 | Gather | 因"18μs"完全弃用 | **阈值 ≥16 候选才用**，建表 1230 cycle（GDUT） |
| 6 | fp16 输入 | 逐点 `GetValue` 手转 fp32 | **先 Gather 再 Cast**（GDUT） |
| 7 | 代码组织 | 1886 行单文件 | 70~941 行 + 按算法拆头文件（nju 9 个） |
| 8 | 收尾屏障 | 31 处 `PIPE_ALL` | 0~9 处，且已窄化到 `PIPE_MTE3` |

**最该改的一条**：**把"每核候选数"提升为模板参数**。
它是 fire 全部性能差异的单一自变量：候选数决定 UB 布局、决定循环次数、决定要不要 Gather。

---

## 7. 顺带修正一个此前的错误结论

我此前写"4 处循环内 `PIPE_ALL` 全在标量路径上，而那条路只有 T1（1 个候选）会走，收益 0.152μs"。
这句话**只对我方 v142 的代码成立**。从 GDUT/whu 的做法看：

- 他们把 `SCALAR_ONLY` 做成**显式模板开关**（GDUT 的 `<DT, USE_PAD, SCALAR_ONLY, BATCH_SPLIT>`），
  说明**标量路径是他们主动选择的、有明确适用范围的路径**，不是"兜底"。
- 而"每核候选数 ≥16 就用 Gather"这个阈值意味着：**只要候选数够，标量路径根本不该存在**。
⇒ 我方的问题不是"标量路径的屏障要不要清"，而是**"为什么会有标量路径"**。
（见 `R9`：r > 3 时是路线错，不是参数错。）
