# Cube（`Mmad`）换掉 `d²` —— 接口可抄性 / 算力账 / 精度判决

作者：子代理 `mmad`（远端，**无 NPU、无 CANN、无判题额度**）　日期：2026-11-25
工作区：`D:\cann_gcc_2026_mfg`　本目录只新增 `REPORT.md` / `scores.txt` / `precision.txt`。
数字生成器：`build/mmad_scores.py` → `build/cube/scores.txt`；`build/mmad_precision.py` → `build/cube/precision.txt`
（两份都可 `python -B` 直接重跑，报告里没有一个手算数字）。

标注约定：`[V]` = 本仓有真机/判题机读数（附出处）；`[M]` = 本报告的算术模型，**不是测量**；
`[R]` = 从**源码逐字**读出的接口事实（附文件:行号）；`[U]` = 未验证。

---

## 结论（先给判决，再给账）

1. **不值得做。**本族（cube 算 `d²`）的**上上限 = +0.68 均分**，前提是"精确复核整段免费 + 出参免费 + 零 MIX 税"——三者全假（`scores.txt` §C）。
2. 真实上限（只免每-lane 算术）= **+0.03 ~ +0.16 均分**，发炮门是 **+0.50**。
3. MIX 税一项（`[V]`，`FEASIBILITY.md:96`）= **−3.94 ~ −5.62 均分**，**单独一项就吞掉上限的 25~190 倍**。
4. 算力侧不背锅：cube 每 pair 比向量臂快 **5.2~11×**（K=8，D=2 折项 K=4 补到 8，利用率 50%）。
5. 出参侧也不背锅：`[V]` `Fixpipe` int8 64×64 = 359 B/tick/核 ⇒ 540~1180 pairs/ns，是向量臂 462 pairs/ns 的 **1.2~2.6×**。⇒ **作废上一阶段用 650 GB/s HBM 锚推的"出参比算术贵 1.42×"**（出参只落 L2，不落 HBM）。
6. 真正的天花板是**可替换面太小**：精确复核只占 ms 臂 **18~19%**（`[V]` 两个独立读数），其内部"每-lane 算术"只占 **6~17%**（按 `RadiusCellExact` 逐指令数反解）⇒ 可置换面 = **臂的 1~3%**。
7. 精度**不是**杀手：翻车集合 100% 被 `|d²−r²| ≤ 12u·max(|x|²,|q|²)` 包住（10 配置 × 2e6 对，越界翻车 = 0）⇒ 保护带逻辑完备；真实 C/r≈5 时带内只有 ~40 对/格。**前提是 cube 真 fp32**（`SetHF32Mode(DISABLE)`，`[V]` 口径）。
8. 判题机 AIC 臂 **RE 4/4**（v441/v444/v448/v449），唯一 Pass 的 `v442-mixonly` AIC 臂是空的 ⇒ 至少要花 **1 发**只为证明"AIC 臂能跑"，而那 1 发必吃 −3.94~−5.62。
9. 口径纠正 4 条（旧的写错了，别再抄）：`SetMadType(MatrixMadType::NORMAL)` 在 CANN 9.2.1 **内核侧不存在**；`armWorth` 门使 **c6 不走 cells 臂**；fp32 Mmad 的 K 粒度是 **8 不是 16**；v710 的"262144 MAC = 0.26 个 64³"是 **4 倍错算**。
10. 本仓**有**一份真编译真跑过的 301 行 cube 样本：`build/devlab/fixpipe/fixpipe_k.cpp`（devlab 910B3 / CANN 9.2.1 / `BUILD_RC=0 INSTALL_RC=0 rc=0`）。"本仓零可抄样本"只对 `refs/ascendc-example-celu/` 与 `docs/` 成立。

---

## §1 接口清单（只列**逐字抄得到**的，附行号）

### 1.1 用户点名的两处：确实零可抄

| 位置 | 检索 | 结果 |
|---|---|---|
| `refs/ascendc-example-celu/` 全树 | `Cube\|Mmad\|Matmul\|MIX` | **1 命中**：`submissions\sohnkee\tests\ut\common\tiling_case_executor.cpp:214` 的字符串 `"Intrinsic_matmul_ub_to_ub"` ⇒ **不是代码，零样本** |
| `docs/research/vector_api.md` | `Mmad\|Matmul\|Fixpipe\|LoadData\|L0A\|L0B\|CO1\|SetMadType` | **0 命中**（`A2` 的命中全是产品名 Atlas A2，不是 `TPosition::A2`；`TQue` 只覆盖 `VECIN/VECOUT`，L220–251） |

⇒ 这两处可以停止检索了，**cube 的唯一信源在 `refs/others/` 与 `build/devlab/`**。

### 1.2 样本 A（真编译 + 真跑 + 有带宽读数）：`build/devlab/fixpipe/fixpipe_k.cpp`（301 行）

引脚（`[V]`：`build/devlab/FIXPIPE.md:3-5`，devlab `c48b9fe22cf1`，910B3，CANN 9.2.1，`BUILD_RC=0 / INSTALL_RC=0 / rc=0`）：

| 行 | 抄什么 |
|---|---|
| L44–45 | `#include "kernel_operator.h"` + 自造 tiling 头（**投递时 4 文件规则 ⇒ 必须内联进 `radius.cpp`**） |
| L54–59 | `namespace matmul { template<typename T> __aicore__ inline void clearWorkspace(T) {} }` —— **MIX 必备空桩**：wrapper 会向每个 MIX 核注入 `matmul::clearWorkspace(workspace)`，CANN 9.2.1 在裸 intrinsic TU 里没声明它 |
| L77–101 | `LoadGmToL1`：`Nd2NzParams p; p.ndNum / nValue / dValue / srcDValue / srcNdMatrixStride / dstNzC0Stride / dstNzNStride / dstNzMatrixStride; DataCopy(l1, gm, p);` |
| L104–119 | `LoadL1ToL0A`：`const int32_t width = 32/sizeof(float);`（**=8，这就是 fp32 的 C0**）`LoadData2DParams p; p.startIndex / repeatTimes = cols/width / srcStride = rows/16 / sid / dstGap / ifTranspose / addrMode;` 循环 `LoadData(l0a[i*cols*16], l1[i*16*width], p);` |
| L122–134 | `LoadL1ToL0B`：`LoadData2dTransposeParams p; p.startIndex / repeatTimes = n/16 / srcStride=1 / dstGap / dstFracGap = n/16-1;` 循环 `LoadDataWithTranspose(l0b[part*16*n], l1[part*16*n], p);` |
| L201–205 | 定位：`LocalTensor<float> l1a(A1,0,4096), l1b(A1,16384,4096), l0a(A2,0,4096), l0b(B2,0,4096), l0c(CO1,0,4096);`（**偏移是字节**，`b` 紧跟 `a`） |
| L210–216 | 同步：`SetFlag/WaitFlag<HardEvent::MTE2_MTE1>(0)` → `MTE1_M` → `PipeBarrier<PIPE_M>()` |
| L218 | `SetHF32Mode(HF32Mode::DISABLE);` |
| L220–223 / L238–239 | `MmadParams mp; mp.m=T; mp.n=T; mp.k=K;` … `mp.cmatrixInitVal = ((i%S)==0); Mmad(l0c, l0a, l0b, mp);` |
| L225–232 | `FixpipeParamsV220 fp; fp.nSize=T; fp.mSize=T; fp.srcStride=T; fp.dstStride=T; fp.ndNum=1; fp.srcNdStride=0; fp.dstNdStride=0;` |
| L246–249 | `SetFlag/WaitFlag<HardEvent::M_FIX>`（**缺这条 = 507015 L0C 读写冲突**）→ `Fixpipe<float,float,CFG_ROW_MAJOR>(gd, l0c, fp);`（**目标可以是 `GlobalTensor`，这就是 L0C→GM 的合法重载**） |
| L251 | `PipeBarrier<PIPE_ALL>();` 之后才 `gd.GetValue(0)` |
| L279–301 | 入口骨架（逐字）：`extern "C" __global__ __aicore__ void fix_pipe_bw(GM_ADDR a, GM_ADDR b, GM_ADDR par, GM_ADDR out, GM_ADDR workspace, GM_ADDR tiling)` → `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);` → `REGISTER_TILING_DEFAULT(...)` / `GET_TILING_DATA_WITH_STRUCT(...)` → `if ASCEND_IS_AIV { ……; return; }` → `AicBody(...)` |

**L0C→UB 走不通**（`[V]` `FIXPIPE.md:84-85`）：`kernel_operator_fixpipe_v2_impl.h:355` 起，UB 目标会连带把 L1 分支按 float 实例化，而 `copy_matrix_cc_to_cbuf` 只吃 `__cbuf__ half*` ⇒ **编译不过**。⇒ AIC 的结果**只能经 GM** 交给 AIV。

### 1.3 样本 B/C（log 里那版提交 / 本仓 radius 自己的探针）

- `refs/others/code/op_kernel/pinv_dsl_window.h`：L23–42 同 1.2 的 `LoadData`/`LoadDataWithTranspose`；L44–47 `if constexpr(sizeof(T)==4) SetHF32Mode(HF32Mode::DISABLE); MmadParams p;p.m=M;p.n=N;p.k=k;p.cmatrixInitVal=init;Mmad(c,a,b,p);`；L50–63 `gemm_v0` flag 纪律；L64–67 `FixpipeParamsV220 … Fixpipe<T,U,CFG_ROW_MAJOR>`。
- `refs/others/code/op_kernel/pinv_cube_residual.h`：L7 `#include "lib/matmul_intf.h"`；L28–31 高层 `matmul::MatmulType` / `matmul::Matmul<A,B,C,C,CFG_MDL> mm; mm.Init(&data.cube,&pipe);`；L215–223 关键注释：**MIX 下 AIV 臂的 `GetBlockNum()` 返回 AI Core 数**（20），不是 40。
- `ops/radius/v448-aicexport4/op_kernel/radius.cpp`：L103–106 空桩；L116–130 `GmToL1`；L132–142 `L1ToL0A`；L144–153 `L1ToL0B`；L177–181 五个 tensor；L185–205 `Mmad` + `Fixpipe<int8_t,float,CFG_ROW_MAJOR>`（`quantPre=QuantMode_t::QF322B8_PRE`、`deqScalar=0x3F800000ull`）；L1756–1774 `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2)` + `if ASCEND_IS_AIV {…} else {AicBody}`。
  **但这整条链在判题机上 RE**（`v448` sid `6b013b1385ad43bbe04e2e14`）⇒ 只能当签名参照，**不能当合法布局参照**。

### 1.4 高层 `matmul::Matmul<>`：结构性不可用（红线：`workspace` 必须严格 0）

`refs/others/code/op_host/linalg_pinv.cpp:248-267` `[R]`：host 侧要 `matmul_tiling::MatmulApiTiling mt(platform)` + `SetAType/SetBType/SetCType/SetShape/SetOrgShape/SetBias/SetFixSplit/SetMatmulConfigParams/SetBufferSpace` + `mt.GetTiling(ot->cube)` 写进 `AscendC::tiling::TCubeTiling`，并且

```
ws[0] = platform.GetLibApiWorkSpaceSize() + ...        // linalg_pinv.cpp 内
```

`GetLibApiWorkSpaceSize()` = 16 MB 级清零（`[V]` `AGENTS-旧项目交接全文.md:477`：16 MB clear > 基线 544 µs）。与本仓 `v848/op_host/radius.cpp:155-156 currentWorkspace[0]=0` 直接冲突 ⇒ **高层 Matmul 整条路判死**。`REGIST_MATMUL_OBJ` 全仓 **0 命中**，连抄都抄不到。

### 1.5 四处口径纠正（旧文档写错，本次逐字核出）

| # | 旧说法 | 实际 | 依据 |
|---|---|---|---|
| 1 | `SetMadType(MatrixMadType::NORMAL)` 必须写 | **CANN 9.2.1 内核侧无此符号**；`MatrixMadType` 只是 host tiling 枚举（`asc/include/adv_api/matmul/matmul_tiling_base.h:159`）。裸 `Mmad` 的 HF32 开关是 `SetHF32Mode(HF32Mode::DISABLE)`（`asc/include/basic_api/kernel_operator_mm_intf.h:461`） | `[V]` `build/devlab/FIXPIPE.md:72-74`；`fixpipe_k.cpp:67-73` 直接写成空宏 `#define FPBW_SET_MADTYPE() do{}while(0)` 并注释了原因。**AGENTS §4.5 第 5 条按字面做不到** |
| 2 | "ms 三格（c4/c5/c6）都走 cells 臂" | **c6 不走 cells 臂**。`RadiusQueryCells` 前置门 `armWorth = n*(0.156 − 6/128) − 1400 − n*128/m > 0`（`v848/op_kernel/radius.cpp:1795`），n<8192 时最大左项 = 8191×0.109 = 893 < 1400 ⇒ 恒负 ⇒ 落 `RadiusGridScan<DD,false>`（L1816） | `[R]` 逐行读；⇒ 本族的落地要**两个**接入点（cells 臂 + grid 臂），成本 ×2 |
| 3 | fp32 Mmad 的 K 补到 16 | **粒度是 8**（C0 = 32 B / 4 B = 8）。⇒ D=2 折项 K=4 补到 **8**（利用率 50%）、D=3 折项 K=5 补到 8（62.5%）、D=2 点积 K=2 补到 8（25%）、D=3 点积 K=3 补到 8（37.5%） | `[R]` `fixpipe_k.cpp:107` 与 `v448:134` 都写 `width = 32/sizeof(float)`；L0A/L0B 对齐 512 B（`docs/real-machine/HIASCEND-CPU-DEBUG.md:491`） |
| 4 | v710 NOTES "16×1024×16 = 262144 MAC ≈ 0.26 个 64³ ⇒ ≈39 ns/面" | **262144 = 恰好 1.0 个 64³**（64³ = 262144）⇒ 是 **149 ns**，不是 39 ns。v710 那句低估 4 倍 | `[M]` `ops/radius/v710-cubedist/NOTES.md:153` |

---

## §2 算力账（全步算术，没有形容词）

### 2.1 一发 `64×64×3` 是多少 ns

`[V]` 三个定标点，互相咬合：

| 读数 | 值 | 出处 |
|---|---|---|
| `Mmad(64,64,16)` | **5.16 tick/call** | `FIXPIPE.md:63`（1024 次：`M0n` = 5284 tick − 空臂 0） |
| `Mmad(64,64,64)` | **20.6 tick/call**（= 4×5.16，**K 线性**） | `FIXPIPE.md:35,62`（`M1n_K64` 23805 vs 预测 23798，+0.03%） |
| 裸 `Mmad` 64³ | **149 ns** | `AGENTS.md:347`（`AGENTS-旧项目交接全文.md:477`） |
| 1 tick | **11~24 core cycle**（未标定），1.8–1.9 GHz 假设 | `FIXPIPE.md:18` |

自洽性：20.6 tick × (11~24) cyc ÷ 1.8 GHz = **126~275 ns**，包住 149 ns ✓。

**目标发数**（D=2 折项，K=4 补到 8）：

```
K=8 的时间      = 5.16 tick × 8/16 = 2.58 tick            （K 线性，[V] 已证）
                = 2.58 × (11~24) cyc = 28~62 cyc
                = 16~34 ns                                 （÷1.8 GHz）
输出 4096 对（64×64）
⇒ 单 AIC:      4096 / (16~34 ns) = 120~256 对/ns
⇒ 20 AIC 满载: 2400~5120 对/ns          ← cube 算力
```

**向量臂对照**（`ρ = 0.156 cycle/element`，40 AIV，1.8 GHz）：

```
每核每 ns: 1.8 / 0.156 = 11.54 对/ns
40 核聚合: 11.54 × 40 = 462 对/ns（等价 2.167 ps/对）
```

⇒ **cube 算力 / 向量臂 = 2400~5120 ÷ 462 = 5.2 ~ 11×。**
⇒ 用户点的那个问题（"能不能超过 0.156 cyc/element"）：**能，而且这是本族唯一成立的一环。** 它不成立的部分在 §2.3。

### 2.2 K 的形态：2/3 还是 4/5

| 形式 | A 向量（每查询） | B 向量（每点） | K_eff | 补到 8 后利用率 | AIC 输出是什么 |
|---|---|---|---|---|---|
| 点积 `2x·q` | `[-2q0,-2q1,(-2q2)]` | `[x0,x1,(x2)]` | 2 / 3 | 25% / 37.5% | `−2x·q`，**还要 AIV 再补 3 条**（见 2.4） |
| 折项 `|x|²−2x·q+|q|²−r²` | `[-2q0,-2q1,(-2q2), 1, Sq−r²]` | `[x0,x1,(x2), Sx, 1]` | **4 / 5** | **50% / 62.5%** | **`d²−r²` 本身，符号即判据** |

⇒ 用户问的"K=3（D=3）还是 2（D=2）"是**点积形式**的答案；**折项形式是 K=4/5**，而折项形式严格更优（同样补到 8，多算 1~2 项换掉 AIV 的 3 条指令，且 `r²` 被吸收、`|q|²` 每查询只算一次）。
⇒ 利用率 25%/37.5%/50%/62.5% 是**诚实的效率**：相对 64³ 峰值有 2~4 倍浪费；把 4 个查询块对角塞进一个 K=16 只会让**输出**变 4 倍，pairs/s 不变 ⇒ 无意义。

### 2.3 出参：上一阶段那条"比算术贵 1.42×"**作废**

上一阶段（`build/cube_matmul/FEASIBILITY.md:61-66`）用 **650 GB/s（HBM 锚）** 算出 `2 B/pair = 3.077 ps`，比值 1.42 ⇒ 判死。**该锚用错了通路**：cube 出参是 L0C→Fixpipe→GM，工作集只有几 MB，**驻 L2，不落 HBM**。`[V]` 实测（`FIXPIPE.md:43-52`，4 个独立读数）：

```
int8 64×64 块 = 4 KB，每次 Fixpipe 固定 11.4 tick（L67-69：固定开销 10~13 tick，与块大小几乎无关）
⇒ 359 B/tick/核
   1 B/pair ⇒ 359 对/tick/核 ÷ (11~24 cyc) = 15~33 对/cyc/核
⇒ 20 AIC = 300~660 对/cyc = 540~1180 对/ns
⇒ / 向量臂 462 对/ns = 1.2 ~ 2.6×        ← 出参不是瓶颈
等价 1 B/pair = 0.85~1.85 ps = AIV 链的 0.39~0.85 倍
```

两条**必须同时成立**的限制（否则回到死路）：
- **必须 int8 出参**（`QF322B8_PRE`）：fp32 出参 4 B/pair ⇒ 3.4~7.4 ps/pair ⇒ 1.6~3.4× AIV 链 ⇒ 死。而 int8 又引入 §3 的 `deqScalar` 生效风险（`C2UB.md:153` 明确"真正的风险在 `deqScalar` 是否生效"）。
- **块不许小于 64×64**（`FIXPIPE.md:69`）：T=16 时 1 KB/10.2 tick ≈ 100 B/tick，延迟绑。

⇒ 结论：**出参从"杀手"降级为"吃掉 39~85% 的收益"**。

### 2.4 `2x·q` 之后再做一次向量 `Adds/Muls` 会吃回多少

| 做法 | AIV 每 pair 的代价 | 吃掉比例 |
|---|---|---|
| 折进 K（A 的第 D+1 / D+2 项） | **0**（`Sx` 每**点**一次、`Sq−r²` 每**查询**一次 ⇒ `O(n)+O(m)`，不是 `O(mn)`） | 0% |
| 点积形式 + AIV 补 `−Sx`、`−Sq`、`+r²` | +2~3 条 / 原 5 条链 | **40~60%** |
| 点积 + 还要 `Muls` 定标到 int8 | +3~4 条 | 60~80% |

⇒ **折项是强制项，不是优化项**；它恰好是"免费的"（摊销到点/查询上）。这也是 §2.2 选 K=4/5 的第二个理由。

**`Fixpipe` 能不能做 `α·C + β·B`：不能。** `[R]` 全部可用字段只有 `nSize / mSize / srcStride / dstStride / ndNum / srcNdStride / dstNdStride / quantPre / deqScalar / reluEn`（`fixpipe_k.cpp:225-232`、`v448:197-205`、`pinv_dsl_window.h:64-67`、`pinv_dsl_block_atomic.h:96` **四处逐字相同**）。`deqScalar` 是"量化前的标量 α"，`reluEn` 是 relu，**没有 β·(另一个矩阵) 的通道** ⇒ 想减 `|x|²+|q|²` 只能折进 A/B 的 K 维（2.4 第一行），或在 AIV 上补（40~60%）。同仓竞争者 `pinv_dsl_block_atomic.h` 也是在 Fixpipe→GM 之后由 AIV 补残差。

### 2.5 真正的天花板：可替换面只有臂的 1~3%

`[V]` 两个独立读数都说"精确复核 ≈ 18~19%"：
- `AGENTS.md` §0.0 千域云分解（`2_roxy/qianyucloud/DECOMP_1124.md`）：建候选 26% / **精确复核 18%** / 标量写回 56%。
- 本简报给的按指令类分解：**向量算术 19%**。

按 `v848/op_kernel/radius.cpp:1556-1631` **逐指令**反解每查询成本：

```
每查询固定面 = 5 × PipeBarrier<PIPE_V> + CompareScalar + GatherMask + 2 × PipeBarrier<PIPE_ALL>
             + 标量 id 循环(nh 次) + 2 × SetValue  ≈ 400 ~ 1400 cycle
每查询每-lane 面 = 5 条向量指令 × al lane / 32 lane/cycle
             al = (used+63)&~63：al=448 ⇒ 70 cyc；al=2048 ⇒ 320 cyc
```

用 `[V]` 反解核对：c4 精确复核 ≈ 18% × 650 µs = 117 µs = 2.1e5 cyc/核；`m ≈ 7300`（由 `C2UB.md:66` 的 1.495e8 pair ÷ n=20480 反推，**推导值**）⇒ 182 查询/核 ⇒ **1152 cyc/查询**。即使 `m = 20480`（512 查询/核）也还有 411 cyc/查询。

⇒ **每-lane 算术占精确复核 6~17%，占 ms 臂 1.1~3.2%。** cube 只能动这一块（`GatherMask`、`CompareScalar`、标量写回、`PIPE_ALL` 一个都动不了）。
⇒ 把这块**免费掉**（不算出参、不算握手、不算保护带）：**+0.03 ~ +0.16 均分**（`scores.txt` §B `CEIL` 行）。
⇒ 连"整段精确复核免费"这种不可能情形也只有 **+0.68**（`scores.txt` §C）。

### 2.6 MIX 税：单项 −3.94 ~ −5.62 均分（`[V]`）

任何 cube 臂都要 `KERNEL_TYPE_MIX_AIC_1_2`，而 MIX 形态**已经被发过炮并测过税**（`FEASIBILITY.md:96`，`v442-mixonly` vs `v431-pairnb`）：`c1 +2.13 µs`、`c2 +5.27 µs(+34%)`、`c8 +6.79 µs(+37%)`、**c4/c5/c6 在 ±0.3% 内**（ms 三格不吃税，µs 三格吃）。

叠到**当前**基线（c1 8.830 / c2 6.940 / c8 7.903 µs）上：

| 口径 | c1 | c2 | c8 | 均分 |
|---|---|---|---|---|
| 加性常数 | 10.96 | 12.21 | 14.69 | **−5.62** |
| 比例 +34%/+37% | 10.96 | 9.30 | 10.83 | **−3.94** |

⇒ **即使 cube 把 d² 变成 0，净收益 = +0.03~+0.16 − 3.94~5.62 < 0。** 这是本报告最短的判决链。

---

## §3 精度判决

### 3.1 判据形状

判题只比较 `d² ≤ r²`，且 first-K 按**扫描序**截断 ⇒ 一个点翻转只影响"该查询的命中集合"，不会级联。所以唯一要回答的是：**`d² ≤ r²` 的真值与 cube 算出的符号在多少点上不一致。**

### 3.2 两个形式的差别不是精度电平，是**平移不变性**

`[R]` `v848` 的 golden `RadiusDist2`（L170-193）**先减后乘**：

```
a0 = x0 - y0; a1 = x1 - y1; d2 = a0*a0 + a1*a1;      // (D=3 再 + a2*a2)
```

⇒ 对坐标整体平移 `+C` **逐位不变**。Gram 折项形式 `|x|² + |q|² − 2x·q − r²` 的每一项都 ∝ C² ⇒ 误差 ∝ C²·u。**这是本族唯一的精度机理，也决定了它只可能靠"保护带"活。**

### 3.3 CPU fp32 模拟（`build/mmad_precision.py`，`[M]` 不是测量）

模拟口径逐条（IEEE-754 单精度，无 FMA）：`gold` 按 `RadiusDist2` 逐位；`cube` 按 A/B 折项 + **16 lane 二进制树**（`p=(p0+p1)+(p2+p3)+…`），`Sx/Sq` 各按 fp32 两乘一加。10 个配置 × 2e6 独立对。

| D | C | r | 翻车对数 | 带内(12u) | 带内(32u) | **带外翻车** | 最坏 γ(实测) |
|---|---|---|---|---|---|---|---|
| 2 | 0 | 0.05 | 0 | 1 | 1 | **0** | — |
| 2 | 0 | 0.10 | 0 | 1 | 1 | **0** | — |
| 2 | 4 | 0.10 | 4 | 57 | 170 | **0** | — |
| 2 | 32 | 0.10 | 348 | 4272 | 11315 | **0** | — |
| 2 | 256 | 0.10 | 24620 | 141645 | 324674 | **0** | — |
| 3 | 0 | 0.05/0.10 | 0 | 0 | 0 | **0** | — |
| 3 | 4 | 0.10 | 1 | 14 | 30 | **0** | — |
| 3 | 32 | 0.10 | 29 | 656 | 1693 | **0** | — |
| 3 | 256 | 0.10 | 3027 | 48606 | 171377 | **0** | — |

（`u = 2^-24`；带 = `|d²−r²| ≤ γ·u·max(|x|²,|q|²)`）

三条判决：

1. **保护带逻辑完备**：`flip_out = 0` 在 10 个配置里全成立 ⇒ 翻车集合 ⊆ 带。这不是"大概能兜住"，是"越界翻车一次都没出现"。
2. **最坏 γ = 20.6u**（实测）⇒ 保护带取 **32u** 才安全（12u 在这批样本里没漏，但离最坏点太近）。带占比 ≈ `k·(C/r)²`，实测 `k ≈ 0.5u`（D=2）/ `0.1u`（D=3）；32u 公式比实测宽 **~140 倍**（安全侧）。
3. **真实量级**：判题数据是稀疏的（命中率 10~20%），`r` 由 `oracle3.py` 改写，坐标量级 `C` **未普查**。若 fixture 在 `[-1,1]` 内生成（C≈0.5）、`r≈0.1` ⇒ `C/r = 5` ⇒ 带占比 ≈ `1.2e-5` ⇒ cells 臂 3.3e6 对里 **~40 对/格**要复算 ⇒ 可忽略。`C/r > 300` ⇒ 带 > 1% ⇒ 复算量 3e4 对/格（仍可向量化）；`C/r > 1000` ⇒ 饱和 ⇒ 死。

### 3.4 三个未验证前提（三个都必须真，缺一即死）

| 前提 | 反证条件 | 现状 |
|---|---|---|
| cube 的 fp32 MAD **真 fp32**（HF32 关） | HF32 泄漏相对误差 6.9e-4（`[V]` `AGENTS.md:347`）⇒ 误差 ×2^13、带 ×2^26 ⇒ **全翻** | 只能靠 `SetHF32Mode(HF32Mode::DISABLE)` + 一发炮验；`[V]` devlab `q8_k.cpp` rc=0 只证 int8 通路，不证 fp32 精度 |
| K 维累加是**树**（不是串行 MAC） | 若是串行，误差量级不变但**分布**变（可能把 12u 抬到 40u） | `[U]`，无文档；只能靠实测 γ 标定 |
| `deqScalar` 生效（int8 出参靠它定标） | 不生效 ⇒ 输出码全错 | `[U]`，`build/devlab/C2UB.md:153` 点名"真正的风险" |

⇒ **精度不是本族的杀手**（保护带完备、真实量级小），但它是"必须吃掉 1 发去验"的成本项；而那 1 发本身就要 −3.94~−5.62。

---

## §4 如果仍要做：落地清单（**不推荐执行**，仅备查）

### 4.1 MIX 落地清单（7 条，每条都会咬人）

1. **整 TU 级** `KERNEL_TASK_TYPE_DEFAULT(KERNEL_TYPE_MIX_AIC_1_2);` 替换 `v848:2169` 的 `KERNEL_TYPE_MIX_AIV_1_0`。`KERNEL_TASK_TYPE(<字面量>)` 会被**静默忽略**（`[V]` `AGENTS.md` §4.5 第 4 条；`fixpipe_k.cpp:283-286` 同注）。
2. **host `SetBlockDim` 每条分支都要减半**：`v848/op_host/radius.cpp:112-156` 里 `wide_axis ? block_dim : 20` ⇒ 40→**20**、20→**10**。MIX 下 `blockDim` 计 **AI Core 数**（`[R]` `fixpipe_k.cpp:284-285`）。
3. **AIV 侧的核数要 ×2**：`GetBlockNum()` 在 MIX/cube 键下返回 AI Core 数（`[R]` `pinv_cube_residual.h:215-223`）⇒ 所有按 40 摊销的常量（`v848:1708` 的 `nc`、`RadiusRunRange` 的 `armWorth`、每核查询区间）都要改成 `GetBlockNum()*2` 派生。
4. **AIC/AIV 分叉**：`if ASCEND_IS_AIV { KernelRadius::Process(); return; } else { AicBody(); }`（`fixpipe_k.cpp:291-300`、`v448:1756-1774`）。
5. **AIV 绝不无条件等 AIC flag**（必 TLE）；`SyncAll` 一次都不许用（`ws=0`，SyncAll 要框架 GM workspace —— `fixpipe_k.cpp:292-294`）。
6. **对齐**：`L1 32 B / L0A·L0B 512 B / L0C 64 B / BiasTable 64 B`（`[R]` `docs/real-machine/HIASCEND-CPU-DEBUG.md:491`）。⇒ `l0a/l0b` 基址按 512 B 对齐（`v448` 用 `A2,0` / `B2,0` 恰好合法，但 §4.4 会改偏移）。
7. **`workspace` 保持 0**：`v848/op_host/radius.cpp:155-156` 不许动；不许引入 `matmul_tiling` / `TCubeTiling` / `GetLibApiWorkSpaceSize`。

### 4.2 `RadiusCellExact` 逐行改法（`v848/op_kernel/radius.cpp:1555-1629`）

```
L1558  al=(used+63)&~63;                            → 不变（喂给 Mmad 的 n 维；al 须是 64 的倍数 ✓）
L1560  for(q<nq)                                    → 改成内层：p 维分块，一次吃 64 个查询（Mmad 的 m=64）
L1564-1571  for d: Adds(v,packed(d),-y_d,al); Mul; Add(u.dist,…)
                                                    → **整段删除**，替换为：从 L1 的 B 面板（x0,x1,Sx,1 常驻）
                                                      与每批 64 个查询的 A 面板（-2q0,-2q1,Sq-r2）做 1 次 `Mmad(64,64,8)`
                                                      → `Fixpipe<int8_t,float,CFG_ROW_MAJOR>(gm_code, l0c, fp)`（`quantPre=QF322B8_PRE`）
L1572  CompareScalar(u.mask,u.dist,a.r2,LE,al)      → 改读回 gm_code：先 `DataCopy` 到 UB，再
                                                      `CompareScalar(u.band,code,0,NE,al)`（保护带见 §3.3，32u）
                                                      ⇒ 带内元素走原精确链，带外直接用符号位
L1575  GatherMask(...)                              → 不变（口径一样：LSB-first 已由 v653 证实）
L1577-1578 双 PipeBarrier<PIPE_ALL>                 → 保留；AIC 侧另需 M_FIX 边（fixpipe_k.cpp:246-248）
L1584-1624 行填充 / 标量 id 循环                    → 不变（cube 动不了这两段，占精确复核的大头）
```
**新引入的两处硬依赖**：① AIC 的 B 面板要在 cell 之间**复用**（每 cell 变一次就白干）；② 每批 64 查询要一次 AIC↔AIV 往返 ⇒ 握手次数 = `m/64` 而不是 `m`，否则握手成本单独就把 6~17% 吃光。
**净效应**：把 `al×5` 条向量指令换成 `al/64` 次握手 + `al` 字节出参 + `al` 字节回读 + 保护带 2 条 ⇒ 最好情况仍是 §2.5 的 +0.03~+0.16，**再叠 −3.94~−5.62 的税**。

### 4.3 若真要发炮，唯一合法的第一发（探针，不是性能）

`[V]` 判题机上任何非空 AIC 臂 = RE（4/4）⇒ 第一发**只能**回答"AIC 臂到底能不能跑"：

1. 新包 `ops/radius/vNNN-cubeprobe/`，4 文件，探针**全部内联**进 `radius.cpp`（`v441` 的教训：多文件只收 4 个）。
2. AIV 臂 = **只调 `KernelRadius::Process()`**（照 `v449` 的做法），任何 RE 只能归因 AIC 臂。
3. AIC 臂 = `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad 64×64×16` → `Fixpipe<int8,QF322B8_PRE>`，**签名逐字抄 `build/devlab/c2ub/q8_k.cpp`**（血缘 `fixpipe_k.cpp`，真机 rc=0）。
4. 值工程：`B[k][j] = (k==j%16)` ⇒ `C[i][j] = A[i][j%16]` 精确 ⇒ AIV 回读 4096 B 比 `0x10101010` ⇒ Pass/WA/RE 三态可判。
5. 门禁：`build\_suite_vec.py` **盖不住这一炮**（`shim2dt.h` 没有 cube 原语，AIC 臂在两列里都不实例化）⇒ 替代门禁用 `build/research/aicshim/check_probe.py` + 判题一发。
6. 预算：探针 1 发（−3.94~−5.62）→ 若 Pass，再 1 发做 fp32 精度/带宽微基准 → 再 1 发才是性能。**≥3 发换一个上限 +0.16 的东西。**

---

## §5 反证条件（出现任一条，本判决作废，重开）

1. **可替换面被推翻**：`RadiusCellExact` 的每-lane 算术占 ms 臂 **≥ 8%**（本报告给 1.1~3.2%）。取证方式：探针把 L1564-1571 的 5 条向量指令换成空实现，看 c4 是否掉 ≥ 50 µs。
2. **MIX 税被推翻**：在**当前**基线上实测 MIX 形态对 c1/c2/c8 的增量 **< 0.5 µs/格**（本报告用 `[V]` +2.13/+5.27/+6.79）。
3. **AIC 臂能跑**：在判题平台上任何一个**非空** AIC 臂 Pass（现已 RE 4/4）。
4. **精度前提被证伪的反面**：真机 fp32 `Mmad` 实测 `|d²−r²|` 误差 > 100u·max(|x|²,|q|²) ⇒ 保护带要开到饱和 ⇒ 死。
5. **出现 c4 < 570 µs 且 `precision == 1` 的 cube 包**（= −12.3%，且均分净增 ≥ +0.5）⇒ 直接推翻本报告结论。
6. **c6 路由变化**：若 §1.5 第 2 条（c6 走 grid 臂）被新版本推翻（`armWorth` 改了口径），可替换面要重算（grid 臂的每-lane 占比更高）。

---

## 附录 A：本次新建 / 可重跑的读数文件

| 文件 | 内容 |
|---|---|
| `build/mmad_scores.py` → `build/cube/scores.txt` | 三个分数口径（CEIL/REAL/GUARD）、MIX 税两解、上限、发炮门反解。`python -B build\mmad_scores.py` |
| `build/mmad_precision.py` → `build/cube/precision.txt` | fp32 折项形式的翻车/带占比/保护带完备性（10 配置 × 2e6 对）。`python -B build\mmad_precision.py` |

## 附录 B：本报告用到的 `[V]` 读数出处清单

`build/devlab/FIXPIPE.md:9-12,18,43-52,63,67-74,84-85`（cube 出参带宽/`Mmad` tick/HF32 开关/L0C→UB 编不过）；
`build/devlab/C2UB.md:66,153`（650 GB/s HBM 锚、c4 pair 数、`deqScalar` 风险）；
`build/cube_matmul/FEASIBILITY.md:61-66,86-96`（L0C→UB 空实现、MIX 税、AIC 臂 RE 台账）；
`AGENTS.md:347`（149 ns / 149 ns 口径、HF32 6.9e-4）、`AGENTS.md` §0.0（成本分解）、§0.3（c4/c5/c6 的 n 分箱）；
`docs/real-machine/HIASCEND-CPU-DEBUG.md:478,484-493`（对齐表、L0 冲突线索）；
`refs/eigh-project/AGENTS-旧项目交接全文.md:463-495`（lib cube 59–90 ns、MIX 四规则、`GetLibApiWorkSpaceSize` 16 MB）。
