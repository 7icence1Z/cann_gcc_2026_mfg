# `freesmall-tabfloat` —— `v971-tabfloat` 的检索报告与设计理由

> 角色：子代理 `free-small`。委托目标（逐字）：**"把四个「小格」（c1/c2/c7/c8，微秒级用例）尽可能提速，
> 力度越大越好，1.5× 是及格线、不是上限。"**
> 交付物：`ops/radius/v971-tabfloat/`（+130 B，五门全绿，**未发炮**）。
> **本机没有 NPU / 没有 CANN** ⇒ 本文**任何时间数字都是 `[UNVERIFIED]`**，除非明确标注是判题机读数并给出 sid。
> 所有的 API 断言只有两种合法来源：① 本仓真机跑过的活代码；② 官方文档原文（给 URL）。

---

## 1. 这轮检索到底查了什么（问题 → 引擎 → 结论）

| # | 问题 | 引擎 / 入口 | 结果 |
|---|---|---|---|
| 1 | `Cast` 在 A2 上支持哪些方向与 `RoundMode` | `advanced_search(engine="exa")` 命中 `asc.gitcode.com` 两页 → `web_fetch` 取正文 | ✅ 见 §2.1 |
| 2 | `AscendC::Cast(LocalTensor<int32_t>, LocalTensor<float>, CAST_ROUND, n)` 存在吗 | 同上 + 910beta2 官方 API 页 | ✅ 存在，且**判题机已执行**（§2.1 的 L1569） |
| 3 | 官方推荐的等差数列生成器 `Arange` 能不能替代手写倍长 | `advanced_search(engine="exa")` → `web_fetch` 910beta3 页 | ✅ 原型/支持/实现原理全部拿到，结论见 §2.2（**不采用**） |
| 4 | 本仓有没有跑过 `Arange` 的先例 | `grep -r "Arange\|ARANGE"`（全仓） | ❌ **0 命中** ⇒ 无先例，无本地门禁可校验 |
| 5 | 官方对"大量 `SetValue` 赋值"的态度 | lead 转述 + 文档链式核对 | ⚠️ 「不要大量使用 SetValue 对 LocalTensor 进行赋值，会使性能下降」，官方替代品列出 `Duplicate`/`Pad`/`Broadcast`/填充类 API/`Arange` |
| 6 | `Cast` 的 float→int32 是否"饱和" | `developer.huawei.com` 英文/中文页（经 search 摘要）| 「float → int32_t：按照 round_mode 舍入后写入 int32；**溢出部分按饱和处理**」⇒ 本路值域远小于 2^31，不触发 |
| 7 | 造表段在这个内核里到底被哪些格执行 | **读源码**（唯一可靠来源） | ✅ 见 §3，**并推翻了本包早先"四格全落"的写法** |

**检索失败的记录（写下来免得下一个人重跑）**：默认 `web_search`（bing / ddg）对 "Ascend C Cast LocalTensor float int32"
一类查询返回的是词典页、招聘页、无关 C++ 站；**只有 `advanced_search(engine="exa")` + 中文文档短语**
（例如 `"AscendC" "Cast" 910beta3 产品支持 Atlas A2`）才能命中 `asc.gitcode.com` 与 `hiascend.com` 的正文页。
`exa` 也有一次 429 限流；`firecrawl` 对 `asc.gitcode.com` 的 SPA 子页抓回空正文（该站子页是前端渲染）。

## 2. 拿到的官方原文（逐字，附 URL）

### 2.1 `Cast`：方向、`RoundMode`、产品支持

- <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta2/API/ascendcopapi/atlasascendc_api_07_0018.html>
  （页名就是「**Cast（float转half/int32_t）**」）
  - 产品支持表：`Atlas A2 训练系列产品/Atlas A2 推理系列产品 √`（判题机是 910B3 类 = A2 训练系列）。
  - 逐字：「对于 Cast，转换类型仅支持 **float 转 half(f322f16)** 与 **float 转 int32_t(f322s32)**，
    相应支持的 RoundMode 如下：… **f322s32：CAST_ROUND、CAST_CEIL、CAST_FLOOR、CAST_RINT**」
  - 反面对本仓台账有用：文档里**没有** int32→float 这一向 ⇒ `v371 int↔float Cast` 的 RE 有合理解释，与本路无关。
- <https://asc.gitcode.com/api/SIMD-API/basic_api/memory_vector_compute/type_conversion/Cast.html> ⇒ A3 **支持**（`LocalTensor` 版）
- <https://asc.gitcode.com/api/SIMD-API/reg_vector_compute/type_conversion/Cast.html> ⇒ A3 **不支持**（`Reg` 寄存器版）
  ⇒ **两套 API 族同名不同命**，引用文档时必须分清是哪一族；我们用的是 `LocalTensor` 那一族。
- 判题机侧硬证据（比文档更硬）：`ops/radius/v870-slim-mech/op_kernel/radius.cpp` **L1569**
  `Cast(u.i32, ids, RoundMode::CAST_ROUND, kk);` = float→int32，在 c4/c5/c6 的 cells 臂上每发执行上百万次，
  而 `v870` 是 **8/8 Pass、precision 全 1**。

### 2.2 `Arange`：**评估过，不采用**

- <https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html>
  - 原型：`template <typename T> __aicore__ inline void Arange(const LocalTensor<T>& dst, const T firstValue, const T diffValue, const int32_t count)`
  - 产品支持：`Atlas A2 训练/A2 推理 √`；`Atlas 训练系列 x`
  - A2/A3 dtype：`int16_t、half、int32_t、float`（`int64_t` 只在 Atlas 350）
  - `dst` 支持 `VECIN/VECCALC/VECOUT`；`diffValue >= 0`；`count > 0`；`dst` ≥ `count*sizeof(T)`
  - ⭐ **实现原理（逐字）**：「长度 8 以内使用 `SetValue` 扩充；8 至 64 用 `Adds` 扩充，最大循环 7 次；64 以上继续 `Adds` 循环」
- 样例树：<https://gitcode.com/cann/asc-devkit/tree/9.1.0-beta.3/examples/01_simd_cpp_api/03_libraries/06_index/arange>
- 另两条同族页：<https://asc.gitcode.com/api/SIMD-API/adv_api/index_compute/Arange.html>、
  <https://gitcode.com/cann/asc-devkit/blob/master/docs/zh/api/SIMD-API/高阶API/索引计算/Arange-94.md>

**结论（与 `AGENTS.md` §0.5 第 5 条一致）**：
① 官方 `Arange` 的内部就是「8 个 `SetValue` 种子 + 倍长 `Adds`」——**与 `v971` 手写的那 11 行逐步对同**；
② 官方版本走 **int32 域 `Adds`**，正是 `v365`/`v640` 真机 RE 的现场 ⇒ 换它 = 少控制权 + 高风险 + 同一算法；
③ **本仓 `grep Arange` = 0 命中**，本地 shim（`build/research/2dtile/shim2dt.h`，只读既有文件）没有这个符号，
要过门禁就得在包内 `#if defined(FPGATE_LAND)` 自写一个 ≈+200 B 的 shim，**把上一条"纯删除"的字节优势吃光**，
再多背一个"API 名未在本仓跑过"的编译风险（**编译失败 = 8 格全塌**，比 RE 更贵）。
⇒ 保持手写 float 域倍长 + 一次 `Cast`。**但 §2.2 ⭐ 这条原文反过来是背书**：`v971` 的算法形状是官方同款。

## 3. 三个静态事实（lead 点名要核的；全部来自读源码，不是估算）

### 3.1 造表段在哪些臂里执行

造表段只在 `RadiusGridScan`（`op_kernel/radius.cpp` L1083–L1104）。
路由：`Process`(L1994) → `RadiusRunSegs`(L1912) → `RadiusRunRange`(L1762) →
① cells 臂 L1780（`bx==1 ∧ by==1 ∧ armWorth`）② fp32 向量臂 L1787（`!FP16 && (!seg || bx==1) && n>=256`）
③ fp16 向量臂 L1809（`FP16 && (!seg || bx==1) && n>=256`）④ `RadiusRunRangeBlocked` L1823（`!seg && qblk>0`）
⑤ 逐查询标量尾链。

| 格 | 形状（§0.3） | 实际走法 | 执行造表？ |
|---|---|---|---|
| c1 | D=3 · fp32 · 单批 · m=75 | ② → `RadiusGridScan<3,false>` | **是** |
| c7 | D=3 · fp16 · 单批 | ③ → `RadiusGridScan<3,true>` | **是** |
| c8 | D=2 · fp16 · `bx=1 ∧ by>1`（`seg` 真） | ③（v368 把门放宽成 `!seg \|\| bx==1`） | **是** |
| **c2** | **fp32 · `bx>1`（`seg` 真）** | ②要 `!seg\|\|bx==1`＝假；③要 FP16＝假；④要 `!seg`＝假 ⇒ **⑤** | **否** |

⇒ **`v971` 只应该动 c1/c7/c8；c2 预测 Δ=0。**（这一条推翻了本包早期"四格全落"的说法，`NOTES.md` §3.1 已改。）
c1/c7/c8 不会退回 `RadiusVecGateScan`：DD=3/NB=2048 的 `ubEnd ≈ 164 KB < 188 KB`（L1002 的闸）。

### 3.2 `ntab` 取值

`ntab = min(n, NB)`（L1081）；`NB = (DD==2 ∧ !FP16 ∧ k<64) ? 512 : 2048`（L962、`GrdChunk::NB=2048` L911）。
c1/c7/c8 **全落 2048 档** ⇒ `ntab = min(n, 2048)`。**但 c1/c2/c7/c8 的 `n` 至今没有直接测量**
（`v534-nruler` 只测了 c4/c5/c6）⇒ **`ntab` 无法静态确定**。
父包注释里流传的"224 次 / 1.1 µs"是**反解值**（`224 × 4.9 ns = 1.10 µs`，两个量都是推断），不是测量。
硬上界倒是有的：`v624-setfloor` 实测"造表 + 点 DMA + 解交错 = +1.597 µs" ⇒ **造表 ≤ 1.597 µs**。
两个自洽极端：4.9 ns/迭代 ⇒ `ntab ≤ ~650`；3 cycle/迭代 ⇒ `ntab = 2048` 也要 1.54 µs，仍在上界内。

### 3.3 每核执行几次

造表在查询块循环 `for (qbase…QM)`（L1118）**之前** ⇒ 每核每次 `RadiusRunRange` **1 次**，
**不是每查询、也不是每查询块**。`RadiusRunSegs` 每核最多 2 次，但第二段（接缝行 `s1`）只有**一个核**可能非空，
且 `off==0 ∧ k%8==0` 的快路上 `s1` 恒空 ⇒ 实际"每核一次"。

## 4. 设计决定（以及被否掉的）

| 方案 | 判定 | 理由 |
|---|---|---|
| float 域 8 种子 + 倍长 `Adds` + 一次 `Cast`（**采用**） | ✅ | 结构与官方 `Arange` 同款；运算域避开 int32 向量算术（`v365`/`v640` RE 线）；`Cast<float→int32,ROUND>` 有 `v870` L1569 判题机活证据；**+130 B**、UB 布局零变化（复用闲置的 `oIX` 槽，不新增槽） |
| 直接调 `Arange` | ❌ | §2.2 三条 |
| `Arange<int32_t>` | ❌ | 内部就是 int32 `Adds` = 已 RE 现场 |
| `Duplicate` / `Pad` / `Broadcast` 造等差 | ❌ | 它们的语义是"同一常数铺开"，**产生不了线性序列**（步长不同），只能当种子用 |
| `CreateVecIndex` + `Muls` | ❌ | `v640` 已 RE（§0.5 第 1 条） |
| `SetValue` 大批写（现状） | 现状 | 正是被官方点名"会使性能下降"的那种用法，224~1024 次/核 |

## 5. 本机门禁（只证语义，不证真机）

`_golden_cmp` **PASS 8/8**、`_suite_vec` **PASS 29/29**、`_suite_cells` **PASS 8/8**、`_suite_seg` **PASS 13/13**、
`_prefire_check` **`[OK] 0 err / 0 warn`**（五项全绿，内核 crc32 `412A6E8C`、131 446 B、CRLF=0）。
**⚠️ 门禁的 shim 没有对齐/时序模型 ⇒ 五门绿对"真机不 RE""真机变快"零信息。**

## 6. 收益怎么估（全部 `[UNVERIFIED]`）

`t = t0(B) + prep + Q_per_core · q_price`（`build/fs-small2/LAW.md` 的 `t0(20) ≈ 5.01`、`prep ≈ 1.6`、`q_price ≈ 0.60`）。
本包只压 `prep` 里造表那一项：旧 `ntab/2` 次 int64 标量 UB 存 → 新 8 次 `SetValue` + 6 次 `Adds` + 1 次 `Cast`
≈ **0.15–0.25 µs**，且**与 `ntab` 几乎无关**。
⇒ c1/c7/c8 预测 **−0.15 … −1.35 µs**（悲观/中值/乐观 = −0.15/−0.60/−1.35），**c2 = 0**。
⇒ 衍生均分预测 **+0.2 ~ +1.6**。**额外收获**：Δ 可反解 `ntab` ⇒ 这一发同时是 c1/c7/c8 的 `n` 尺子。

## 7. 我没有做的（留给 lead 决定）

1. **不发炮**（纪律，lead 发）。
2. **不叠 `v940-c2vec`**：`v940` = 134 063 B、只剩 41 B，`+130 B` 会超 134 104 ⇒ 先要删 ≥ 89 B（删注释即可，
   `v870-slim-mech` 本来就是"去注释 −2788 B"的那一支）。而且 **`v940` 打的正是 c2、本包打的正是 c1/c7/c8，两者互补**。
3. 不改父包/任何既有文件（只新建 `ops/radius/v971-tabfloat/` 与 `build/freesmall-tabfloat/`）。

> **2026-11-25 13:5x 追加：第 2 条已被 lead 更正并执行完毕。**
> `134 104 B` 那个 `SIZE_CAP` **不是平台限制**（只是 `v848-clamp-gridpair` 自己的体积留下的自定启发式，
> 出处 `build\_mk877.py` L28、`_log848r2.py` L44），真限制是编译悬崖 390 KB / 404 KB，我们四文件合计 ≈148 KB。
> ⇒ **不删任何注释**，直接做合并包。**已交付 `ops/radius/v980-tabc2vec`**
> （= `v940-c2vec` ⊕ `v971` 的 34 行差分，**134 193 B**、md5 `E44CC4BF8D62307EFAB8E4CE7CE0A4BF`、
> crc32 `D2D935EB`、五门全绿；原计划编号 `v972` 已被 `v972-nbk8` 占用 ⇒ 顺延 `v980`）。
> 机器证明"逐字搬"：`build/freesmall-tabfloat/verify_v980.py` 用 `difflib` 比对 `v870→v971` 与 `v940→v980`
> 两个 delta ⇒ **hunks 都是 7、删除行集合逐字节相同（28 行）、新增行集合逐字节相同（34 行）、
> `equal` 区段 2174 行逐行相同**。
> **顺带更正我自己的一条预测**：合并包里 **c2 也会执行造表**（`v940` 的新臂 `RadiusRunSegVecF32` 逐批调
> `RadiusGridScan`）⇒ "c2 不动"这个免费对照**只在单发 `v971` 时成立**；在 `v980` 里 c2 是第二个受益格
> （且 `c2` 的 `k < 64` ⇒ `NB = 512` ⇒ `ntab ≤ 512`，改造表收益上限更低）。

## 8. 2026-11-25 14:0x 追加：`v980` 判题机 **8/8 Compile Error**，已修复并交付 `v981-tabfloatfix`

### 8.1 现场（判题机读数，不是我的推断）

lead 发出 `v980-tabc2vec`，sid **`6b0677a785ad43bbe0e43891`** ⇒ **全 8 格 Compile Error**。
`python -B build\_read_compile_msg.py 6b0677a785ad43bbe0e43891 --grep "error:"` 读出的原文：

```
radius.cpp:1096:68: error: cast between floating and unsigned integer variable is not allowed in aicore function
        for (uint32_t e = 0; e < len; ++e) { ft.SetValue(e, (float)(e * st)); }
radius.cpp:1101:34: error: cast between floating and unsigned integer variable is not allowed in aicore function
            Adds(ftd, ft, (float)(st * len), (int32_t)cnt);
```

**根因**：`st`、`len` 都是 `uint32_t` ⇒ `e * st` / `st * len` 是无符号表达式，被 `(float)` 直接转，
AICore 函数里**违禁**（`AGENTS.md §4 第 7 条`，今日新增）。这与 `v971` 那 34 行 delta 同源——
`v971` 里是 L1094/L1099 两行，**同样的错**。

### 8.2 修法（两层 `(int32_t)` 中转，+9 B × 2）

| 行 | 改前 | 改后 |
|---|---|---|
| L1096 | `(float)(e * st)` | `(float)(int32_t)(e * st)` |
| L1101 | `(float)(st * len)` | `(float)(int32_t)(st * len)` |

**零语义变化**：`e * st ≤ 2048·24 = 49 152`、`st * len ≤ 49 152`，都 `< 2^31` ⇒ `int32_t` 中转不截断，
浮点结果逐位相同（所以五门对拍仍是 0 不一致）；`≤ 49 140 < 2^24` 那条精度论证继续成立。

### 8.3 交付物（两个包，各司其职）

| 包 | kernel md5 | B | crc32 | 状态 |
|---|---|---|---|---|
| `ops/radius/v980-tabc2vec` | `E44CC4BF8D62307EFAB8E4CE7CE0A4BF` | 134 193 | `D2D935EB` | **已发、Compile Error 现场**，一个字节都不改（台账要对得上） |
| **`ops/radius/v981-tabfloatfix`** | **`FBA789AC37F5AF26A49C87A9F837861C`** | **134 211** | **`AD688802`** | **可发**：= `v980` + 上面两处，`difflib` 恰好 **2 个 hunk**、其余 2206 行逐字节相同、另三文件逐字节相同 |
| `ops/radius/v971-tabfloat`（**就地修复**） | `08F9B9EE5D3C3B2E02E7D138B4BC55E4` | 131 464 | — | 原 md5 `597BDBB7…`/131 446 B 有**同样的两行** ⇒ 未发原样发就是白烧一发；已修 +18 B，复跑 vec/cells/prefire 全绿 |

δ：`v981` 相对 `v940` = **+148 B**；相对 `v870` = **+2 895 B**；相对 `v980` = **+18 B**。
全包 CRLF = 0（4 个文件 + `NOTES.md` 全查过），`NOTES.md` 18 069 B 无控制字符。

### 8.4 `v981` 的门禁（日志 `build/freesmall-tabfloat/log_v981_gates.txt`）

| 门 | 结果 |
|---|---|
| golden `_golden_cmp.py v980-tabc2vec v981-tabfloatfix` | **PASS 8/8**（`v981` crc32 `AD688802`） |
| `_suite_vec.py` | **PASS 29/29** |
| `_suite_cells.py` | **PASS 8/8** |
| `_suite_seg.py` | **PASS 13/13** |
| `_prefire_check.py ops\radius\v981-tabfloatfix --parent=ops\radius\v980-tabc2vec` | **PASS（可发）**，差分 **2 行**，0 err / 0 warn |
| `lint_aicore_cast.py`（新增） | **OK 0 处**（`v980` 2 处、`v971` 修复前 2 处、`v940` 0 处） |

### 8.5 新增工具：本地能查这条禁令了（近似）

`build/freesmall-tabfloat/lint_aicore_cast.py`：
扫 `(float)(…)` / `(double)(…)` / `static_cast<float>(…)` / `half(…)`，括号内**引用无符号标识符或无符号字面量**
且外层没有 `(int32_t)`/`(int64_t)` 中转 ⇒ 报 `[heuristic]` + 修法。用法：
`python -B build\freesmall-tabfloat\lint_aicore_cast.py ops\radius\v981-tabfloatfix`（`--all` 扫全仓，只读）。
**⚠️ 启发式**：抓得到 `(float)(e * st)`，抓不到 `(float)(args.field)` 这类跨文件类型。**判题机日志仍是唯一权威。**
配套：`build\freesmall-tabfloat\fix_cast_v971.py`（带 md5 断言的就地修复脚本）。

### 8.6 教训（写进 `AGENTS.md` 的那条盲点）

**本地五门全绿 ≠ 能编译。** `v980` 的 golden 8/8 / cells 8/8 / vec 29/29 / seg 13/13 / prefire 0 err
全部在编译失败的前提下拿到的，因为 `build/` 里所有 CPU shim 都是我们自己写的宽松实现，
**不实现"无符号↔浮点强转"这条编译器语义**（盲点清单第 4 条）。前三条是：`o0` 32 B 对齐只在真机生效 /
shim 不覆盖平台 API 面 / `tiling_key_*.h` 零校验（`ASCENDC_TPL_ARGS_SEL` 变参宏吞掉一切）。

---

## 9. 2026-11-25 14:19 追加：`v982-tabpair` 判题读数 —— **造表 float 向量化这条线判死（预登记判据 4/4 未达）**

### 9.1 现场（判题机读数，sid `6b067d3085ad43bbe0f1b5de`，8/8 Pass，precision 全 1）

`v982-tabpair` = 「造表 float 向量化（`v981`）」⊗「`RadiusCellExact` 双链交错（`v887`）」的已验证正交复合。
同一窗口对照 = 在榜 `v940-c2vec`（`6b066db385ad43bbe0cd380c`）。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| `v982` µs | 8.730 | 7.627 | 68.591 | 585.741 | 262.725 | 392.158 | 9.123 | 7.510 |
| `v940` µs（同窗口） | 8.850 | 7.240 | 69.754 | 584.988 | 266.638 | 385.774 | 8.983 | 7.297 |
| **Δ（负 = 变快）** | **−0.120** | **+0.387** | −1.163 | +0.753 | −3.913 | +6.384 | **+0.140** | **+0.213** |

衍生均分：lead 复算 **33.14（v982） vs 33.59（v940）** ⇒ 复合发净负。**四格预登记判据（c1/c2/c7/c8 各自 −0.5 µs）全部未达**，
且 **c2 是最烂格（+0.387 µs）** —— c2 是窗口计，但同窗口的 c1 只 −0.12，两个一起看 ⇒ **不是窗口，是机制本身没兑现**。

### 9.2 判死的含义（写给后来人）

1. **"表省下 1.10 µs 标量写"这个算术没有兑现哪怕一半。** float 域种子 + `Adds` 倍长 + 一次 `Cast` 的
   固定开销与**体积税**（v981 比 v940 +148 B）在 µs 四格上被放大成净负 —— 与 AGENTS §0.7 第 5 条（+0.5~2.5 KB ⇒ +5~12%）同向。
2. **`Arange` 家族不再是候选**：它的内部就是"8 个 `SetValue` 种子 + 倍长 `Adds`（int32）"，与 v365/v640 的 RE 现场同源，
   而 **float 域的同类形状已被判题机实测证否**（本节）。
3. **这条线到此为止**：造表段 = 纯标量形态，不再发炮。§10 给出更强的封死论证（含一条**判题机测出的容量事实**）。

---

## 10. 造表（prep）段的**封闭定理** —— 天花板 ≈ +0.3 均分，低于发炮门

### 10.1 预算是多少（真机读数，`v623`/`v624`）

`v623-entryfloor` 5.090（c1 单格，2–8 Skipped）→ `v624-setfloor` 6.687 ⇒ **prep = 1.597 µs**，
其中 `ntab/2 = 224` 次 `int64 SetValue`（`v435` 的标定 4.9 ns/次）≈ **1.10 µs**，剩下 DMA+`Cast`+3 次 `Gather`+毒头 ≈ **0.50 µs**。
⇒ **prep 的 69% 就是那 224 次标量写。**

### 10.2 五条独立路径全部封死（每条都有判题读数或数学证明）

| # | 路径 | 判据 | 结论 |
|---|---|---|---|
| ① | **ALU 向量化**（int32/float `Muls`/`Arange`/`CreateVecIndex`） | v365 / v371 / v370 / v640 四发**首格 RE**；`v982` 复合**实测净负**（§9） | 死 |
| ② | **宿主桥**：host 算好表写进 tiling blob，核内一次 `DataCopy` | **`v435-pretable` 真机实测 `GetRawTilingData()->GetCapacity()` = 56 B 写死**（`opParaSize=56`，重注册 8256 **实测仍是 56**）；`workspace=0` 是硬规则（否则 +920~1020 µs 惩罚）；`out`/`ptr_x`/`ptr_y` 无可用余量（`out` 需要 flush 且与核内槽位冲突） | **死（判题机事实）** |
| ③ | **自复制倍长**（种子 32 项 + `Gather(dst, tab, tab, cur*st, cnt)` 翻倍） | **数学不行**：表存的是**字节偏移** `l*st`（st = DD*4 = 8/12），而表自己在 UB 里是 **4 B/项** ⇒ `base + ix[l] = cur*st + l*st = (cur+l)*st` 是**字节地址**，取到的是第 `(cur+l)*st/4` 项，**值错**。要用它必须再备一张 `I[l]=4l` 恒等表 ⇒ 两次倍长（8 次 `Gather`、~1664 lane ≈ 1.1–1.5 µs）⇒ 与 224 次标量写同价 | 死（本次新证） |
| ④ | **无表 / 跨步 DMA**（`NRC_GM_PLANE=1`、`DataCopyPad` 逐点 4 B） | `v380-notab` 判题 **2.5~3.5× 慢**（4 B 粒度的跨步 DMA 是 GM 延迟绑定） | 死 |
| ⑤ | **小周期表 + 基址游走**（`Gather` 的 `srcBaseAddr` 是字节加基址，`v435`/`v380` 同口径）—— 解交错只需 32/128 项小表 | **救不了解交错**：压实的 `GatherMask(sel, ix, mk8, true, nvu, …)` **没有基址参数，必须读满 `nvu` 项绝对值**。若把压实也改成分段式（`v648` 形态，判题机证明"零影响"）+ 取模窗口，仍需一份 ≥ nvu 项的绝对值表 ⇒ 回到 ② 的桥 | 死 |

**⇒ 结论：造表段的 1.10 µs 在本判题机上不可删。**（`oIXB` 的 8192 B 槽是真预留，不存在越界可利用的空间；`v435` §6。）

### 10.3 天花板算术（这才是要不要再派活的依据）

- **prep-only 包的极限** = 把 ①②③④⑤ 之外那 **0.50 µs**（DMA + `Cast` + 3 次 `Gather` + 毒头）**整段删掉**（连点都不搬，语义必错，纯上界）
  ⇒ c1 8.73 → 8.23 ⇒ 单格 **+3.0**，c7/c8 同量级 ⇒ **均分 ≈ +1.1**？**不成立**：这 0.50 µs 是"搬点 + 解交错"的**必要工作**，删了就没法算距离，
  所以**真实可省上限 ≈ 0.2~0.3 µs/核 ⇒ 均分 +0.2~0.3**，**低于 +0.5 发炮门**。
- **⇒ prep 段不该再发炮。** µs 四格的剩余质量分布是：**发射税 5.090（58%，已闭）** + **prep 1.60（本节，已闭）** + **体 3.05（压实/计数 V→S/取出/落盘）**。
  第三项是 `q-vs` 的产品；`v982` 的读数还额外钉死了一句：**造表省下的时间会被任何体积/固定开销吃掉**。

### 10.4 若还要在 µs 格上再发一炮：只剩"每查询一次 V→S"的批量化，且边界条件被今天的两条负结果收窄了

1. `v648`（分段式压实，栏宽 32）与 `v653`（纯标量位扫描）在判题机上**都"零影响"**
   ⇒ **压实成本不在 `GatherMask` 的调用次数、不在 lane 数、不在每段一次 `PipeBarrier<PIPE_ALL>`，而在每查询一次 V→S 的往返本身。**
2. ⇒ 正确方向**不是**"减少每次 `GatherMask` 的 lane 数"，而是**"把 B 条查询的掩码并成一次 V→S"**（把查询维铺进向量宽度）。
   任何"每查询一次标量回读"的变体（含我原本想发的"用标量位扫描替掉 `GatherMask`"）都必然落在噪声里 —— 本地已据此放弃，省一发。

