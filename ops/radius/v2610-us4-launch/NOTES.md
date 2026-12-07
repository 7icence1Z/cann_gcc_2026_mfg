# v2610-us4-launch —— µs 四格「启动 / 入口 / prep」压缩

> **状态：不发射（`sid: 未发`）。包体已回退为「父包的注释裁剪等价体」。**
> 本包原本承载的唯一机制（D=2 交错布局免解交错，代号 `pairMode`）在**判据与语义两条上都失败**，
> 详见 §3。要复现那版被撤销的代码，跑 `python -B build/v2610_make.py`（8 条锚点补丁，逐条 assert）。

---

## 0. 一句话结论

在 `v2605-us4-break5` 这套机身下，**µs 四格（c1/c2/c7/c8）的「启动 + 入口 + prep」已经穷尽**：
所有可压的构件要么已闭线（有判题读数），要么是结构性的（`ix` 表 0.798 µs、`NB`/UB 布局），
唯一还剩的一项 —— **D=2 的 4096 float 解交错 prep（≈0.2~0.3 µs/格）** —— 想省掉它就必须把
`d2[i] = sq[2i] + sq[2i+1]` 这个**相邻对求和**交给 `PairReduceSum`，而该接口在我们离线文档里
**只有名字、没有语义**；用自造 3-op 版本实测**不 bit-exact**（§3 a）。即使语义能对上，
它只值 **+0.15~0.24 均分**，低于 **+0.5** 的发炮门（§3 b）。⇒ **不发。**

---

## 1. 血统与 md5

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2605-us4-break5`（本包只从它复制，**从未改动父包**） |
| 父包 kernel md5(12) | `5d1c92d6ae79` / 347 543 B |
| 父包 host md5(12) | `f5eadc1cf0b4` / 29 929 B |
| 父包 tiling md5(12) | `28ddfd862c53` / 3 447 B |
| 父包 tiling_key md5(12) | `afada4ae46bf` / 3 430 B |
| 父包源码合计 | **384 349 B**（不含 NOTES） |

本包（现状，等价体）：

| 文件 | 大小 | md5(12) | 与父包关系 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 347 543 B | `5d1c92d6ae79` | **逐字节相同** |
| `op_host/radius.cpp` | 28 734 B | `0e0d4f448a59` | 仅删注释（−1 195 B） |
| `op_kernel/radius_tiling.h` | 3 316 B | `84e0b331de71` | 仅删注释（−131 B） |
| `op_kernel/tiling_key_radius.h` | 3 171 B | `62b96b7e9fa2` | 仅删注释（−259 B） |
| 源码合计 | **382 764 B** | — | < 386 000（任务限）/ < 390 KB（平台限） |

`CRLF=0`、无 BOM、4 个文件、`workspace_bytes` 未触碰（沿用父包的 0）。
注释裁剪脚本：`build/v2610_size.py`（归档 `build/v2610/trimmed_comments.txt`，52 行 / 6 880 B）。

**本包现状的门禁读数**（等价体，2026-12-06）：

| 门 | 命令 | 结果 |
|---|---|---|
| 34 例语义门 | `python -B build/v2202_suite/run_suite.py v2610-us4-launch` | **`34/34 PASS` / `RESULT: PASS`** |
| P1 列三向门（`SmallDirect`，本仓唯一能跑到它的门） | `python -X utf8 -B build/v2610/pairgate.py` | **22/22：golden 全 PASS、与父包逐字节相同、`pair=0`**（`build/v2610/pairgate_equiv.log`） |
| 尺寸 | — | 382 764 B < 386 000；`CRLF=0` |

---

## 2. 唯一变量（**历史版本，已撤销**）

真源不是本目录，而是 **`build/v2610_make.py` 的 8 条锚点补丁**（每条 `count==1` 断言）：

| # | 位置（父包口径） | 内容 |
|---|---|---|
| E1 | `RadiusSmallDirect` UB 块 L2477–2520 之后 | 追加 `oP2 = uEnd2`(16 KB) / `oQP = oP2+16384`(128 B) / `uEnd3 = 183 296 B`，3 条 `static_assert` |
| E2 | L2601 `constexpr float negSt` 之后 | `const bool pairMode = (DD == 2) && (al <= 2048u) && ((kk == 4) \|\| (kk == 8)) && (!segA);` |
| E3 | L2606–2610 DD==2 的 `pmsk` `Duplicate` ×2 | 包进 `if (!pairMode)` |
| E4 | L2641 DD==2 解交错入口 | 开 `if (!pairMode) {` |
| E5 | L2674 解交错收尾 | 闭块并加 `else { pn=2*n; pe=2*al; if (pn<pe) Duplicate(raw[pn], GRID_FAR, pe-pn); PipeBarrier<PIPE_V>(); }` |
| E6 | 解交错之后 | `LocalTensor<float> p2(VECCALC, oP2, 4096u); qpair(VECCALC, oQP, 32u);` |
| E7 | L2773–2788 的 5 条向量算术（`Adds/Mul/Adds/Mul/Add`） | 换成 `if (pairMode) { 2×SetValue 造 qpair; Sub(6参/广播 1 块=4 对); Mul; PairReduceSum } else { 原 5 条 }` |
| E8 | 模板定义之前 | `#if defined(FPGATE_LAND)` 的本地桩：`BinaryRepeatParams`、`PairReduceSum`、6 参 `Sub`（**仅在本地 shim 下存在，真机走 CANN 头**） |

**为什么不是已封方向**：不是 blockDim、不是 AIV_ONLY、不是屏障、不是造表向量化、不是写端攒批 ——
它是「**省掉每核一次 4096 float 的数据搬移**」，此前从未被提议过。

---

## 3. 为什么撤销（两条独立理由，任一条都足以否决）

### (a) 语义不可证：本地三向门 6/22 行不一致（**既有 34 例门禁对此完全失明**）

工具 `build/v2610/pairgate.py`（**新建，只读复用** `run_suite.py` / `ab2dt.py` / `tools/radius_ref.py`）：
把驱动改成 `RadiusRunRange<DD, FP16, true>` 后，逐行给三份证据 —— ① 与 `radius_ref.golden`
逐 token 比、② 与父包输出**逐字节**比、③ `pairMode` 触发计数。日志 `build/v2610/pairgate.log`。

| 用例 | bn | 父包gold | 本包gold | 逐字节 | pair |
|---|---|---|---|---|---|
| c8-n2048-f16 | 1 | PASS | PASS | 同 | **0** |
| c8-n2048-f16 | 8 | PASS | **FAIL** | **异** | 27 |
| c8-n2048-f16 | 20 | PASS | **FAIL** | **异** | 35 |
| c8-n1024-f16 | 20 | PASS | **FAIL** | **异** | 20 |
| c8-n1025-f16 | 20 | PASS | **FAIL** | **异** | 20 |
| c8-n448-f16 | 20 | PASS | **FAIL** | **异** | 20 |
| c8-n2048-f32 | 20 | PASS | **FAIL** | **异** | 20 |
| c1/c7（D=3）、c2（bx=2）、k5、n=4097 反例 | 1,20 | PASS | PASS | 同 | 0 |

失败细节同时出现**假阳性与假阴性**：
`q0[s0] got(0,765) gold(-1,-1)`（不该命中却命中）/ `q0[s0] got(-1,-1) gold(0,507)`（该命中却丢）。
⇒ 错在**相邻对求和**（`PairReduceSum` 的语义/参数），不是常量偏置或边界。离线文档
`build/doc-api/CANN_API.md` L704 只把 `PairReduceSum` 列进《归约计算》目录，**没有任何签名或语义**；
本仓唯一真机先例（`build/elecops/ref/swiglu_jnu_operators-selling/.../swi_glu.cpp:241`）不足以反解参数。
**没有 NPU 就无法证明它 bit-exact，所以不能发。**

### (b) 收益不过闸

被省掉的是 DD==2 那一份解交错 prep：2 次 `GatherMask` + 2 道屏障，作用在 `2·al = 4096` float 上，
**每核一次**。按 `v940` 口径 prep ≈1.381 µs 里的这一段估 **0.2~0.3 µs/格**，且只有 **c8** 满足
`DD==2 ∧ kk∈{4,8} ∧ kk8==kk ∧ bx==1 ∧ by>1 ∧ nq≤16`（c2 被 L2434 的 `bx>1 ∧ !segA` 挡在厚路径；
c1/c7 是 D=3，不适用）。逐格换算：

- c8：`7.043 → ≈6.8 µs`（−2.8%）；其余 7 格 0 变化；
- 均分：`0.069（每 1%）× 2.8% ≈ **+0.19**`，乐观口径 **+0.24**。**< +0.5 发炮门。**

> 顺带记一条已核事实：交错布局的**每查询算术本来是中性**（367 vs 366 cycle/query，rem=2 口径）
> ⇒ 这条线即便做对，**收益只可能来自 prep，不来自 body**。

---

## 4. 本条线的审计结论：µs 四格「启动/入口」已穷尽（逐项有读数）

1. **没有 TBuf/TQue/InitBuffer 可删** —— 内核是裸 `LocalTensor(TPosition::VECCALC, offset, len)` 风格；
   `v2605` 全文件无 `TPipe`（子代理简报里「多处 TBuf/TQue InitBuffer」是**错的**）。
2. **入口标量读只有 2 次 GM tiling**（P1 薄路径），启动前无 `SetTiling` 级 GM 读；
   `SetTiling` 不读 `ptr_x/ptr_y`（简报该条也是错的）。
3. **入口代码体积不是杠杆**：`p00entry`（执行符号 −96.7%）热态 0 收益；+182 680 B 死码 = **0.005 µs/KB**。
4. **`blockDim` 不能降**：判题机三点 `t0(1)=3.547 / t0(20)=5.090 / t0(40)=12.357`；
   20→40 段 0.363 µs/块、1→20 段 0.0812 µs/块；少核会把机身按 `20/B` 放大。四扫（16/20/24/48）
   与 `v1702-bd20all`（40→20）都是负结果。
5. **`AIV_ONLY` / `KERNEL_TASK_TYPE_DEFAULT` 是死门**（Tiling 模板编程下不生效，官方原文）；
   `SetScheduleMode(1)` +5~12。发射侧杠杆全部测完。
6. **`ix` 造表 0.798 µs 结构性**（`Gather` 与 `GatherMask` 两处读同一张表），换形态收益 ≈0。
7. **prep 里唯一可动项 = DD==2 解交错** ⇒ 见 §3。
8. D=3（c1/c7）**无可省项**：3-lane 归约需要 1-lane 偏移视图 = 32 B 基址红线，真机不允许。

⇒ **要让 c1/c2/c7/c8 追上 `tbest`（5.05/4.37/5.15/4.39 µs），靠的不是启动，是「每查询一次 V→S」那条结构**；
`t0(20)=5.090` 本身就高于 c2/c8 的 `tbest`（产品事实，别再当参数调）。

---

## 5. 副产品（比本包更重要）：既有门禁对 `RadiusSmallDirect` **零覆盖**

`RadiusSmallDirect` 是 P1（`code==1`）在判题机上**唯一**的薄路径（入口 L6245–6249 与
`RadiusRunRange` L3782 两处显式特化调用），但本地五门一次都跑不到它，三条**互相独立**的原因：

1. `build/research/2dtile/drv.cpp:91` 调的是 `RadiusRunRange<DD, FP16>(a)` ⇒ 第三参 `SMALL_US`
   走默认 **false** ⇒ L3782 的 `if constexpr (SMALL_US)` **整块被丢弃**；
2. 即便驱动改成 `true`，父包 L2444–2445 `if (kk8 == kk) { if (nq > 16) return false; }` 也会在
   **`bn=1`（nq=75>16）拒收** ⇒ 34 例（几乎全是 `bn=1`）仍进不去；
3. 34 例里唯一带 `bn=20` 的是 `c2-d2k8-f32-bx2by2`，而它是 `bx>1 ∧ segA=false` ⇒ L2434 直接拒收。

**变异实验证据**（`build/v2610/pairfire.log`）：把 `pairMode` 里的广播 `Sub` 变异成
`Sub(p2, raw, raw, …)`（p2 恒 0 ⇒ 所有点都算命中），34 例 **`34/34 PASS` / `RESULT: PASS`**。
⇒ 「六门全绿」对这条路径**等于零证据**。

**新增资产**：`build/v2610/pairgate.py` —— 唯一能驱动 P1 列的本地门：
`python -X utf8 -B build/v2610/pairgate.py`，输出 golden / 逐字节 / `pair` 计数三份证据。
**顺便首次给现有基线 `v2605` 的 P1 列补上了 golden 证据：22/22 行 PASS（含 bn=1/8/20、D=3 对照、
`nohit`、`r=0`、`ignore_same`、`k=5` 与 `n=4097` 两条反例）** —— 此前该列没有任何本地语义证据。

⚠️ 任何以后改 `RadiusSmallDirect` 的包，都必须跑 `pairgate.py`，否则「门禁全绿」不成立（AGENTS §9 ⑳ 的实例）。

---

## 6. 预登记判据（若将来有人在 NPU 上确认了 `PairReduceSum` 语义）

1. 真机探针：单独算子，`PairReduceSum<float>(dst, src, rows, 64, 1, 1, 8)` 在
   `src = [a0,b0,a1,b1,…]` 上必须给出 `dst[i] = a_i + b_i`；换 `rows` 再验一次线性；
2. 复现 `build/v2610_make.py` → `pairgate.py` **22/22 PASS**（含 6 行 `pair>0`）；
3. **仅当**本地重构后的 c8 预估 ≤ 6.30 µs（即 ≥ −10%，均分 ≥ +0.7）才发；否则这条线收益不过闸，
   应当**永久关闭**（写进 `CLOSED_LINES`，附本报告 §3 b 的算术）。

---

## 7. 边界与未验证

- 本包**未提交**，`sid: 未发`；包内不含任何别人的 sid。
- 所有 µs/分 数字都是 **`[UNVERIFIED]`** 模型账（依据：`v940` 口径 prep 1.381 µs、`t0(B)` 三点、
  每 1% ⇒ 均分 0.069）。没有一项是本包实测。
- 本包 kernel 与父包**逐字节相同** ⇒ 它的判题读数将等于父包（若有人误发，不会变差但也没有收益）。
- 未改动 `ops/radius/` 下任何其它包、未改 `build/` 既有脚本、未做任何 git 写操作、未接触 NPU。
