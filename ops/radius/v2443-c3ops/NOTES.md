# v2335-us4-fma —— µs 薄路径平方距离链：`Mul + Add`（两次舍入）→ `MulAddDst`（单次舍入）

**sid = 未发**（本包只做本地门禁 + 执行计数探针，**未提交平台、未跑判题机**）

> 这一炮不是"再挤 0.3 µs"，而是**第一次把 `AGENTS §0.2` 那条「⛔ FMA 融进 `d2` ⇒ 必 WA」拿去做实证**。
> 全仓此前只有纸面断言（`build/c4_big_gain/DESIGN.md` L337–340、`build/devlab/notes/TIGHTLOOP.md` L63、
> `build/dotverify/dotapi/REPORT.md` L30），**没有任何一发包真跑过 FMA**（`ops/radius/*` 里 `MulAddDst`/`Axpy` 命中 0 次）。
> ⇒ 本包的产出 = **一个可判的二进制 + 一条预登记判据**；分数涨不涨是次要的。

| 项 | 值 |
|---|---|
| 血统（整目录复制） | `ops/radius/v2323-v2202-best`（kernel `338 609 B / 6 084 行`，md5 `2dff59733beba102f561d204fe553cd0`），**不是** `v2334-us4-b16` / `v2334-arith5` |
| 本包 kernel | **`340 492 B / 6 102 行`**，md5 `6c4387b2b496c7750af718932ce9b9d9`，CRLF 0 / BOM 无 |
| 其余 3 文件 | 与血统包**逐字节相同**：`op_host/radius.cpp` `22 801 B` `3a9117f4cbec71b55c9dc38203abcd38`、`op_kernel/radius_tiling.h` `1 562 B` `1036a15004028cf2b3069319c56a7618`、`op_kernel/tiling_key_radius.h` `3 430 B` `afada4ae46bf3485043760dd0bd40bde` |
| 4 文件合计 | **368 285 B**（< 390 000，余 **21 715 B**） |
| 相对血统包的 diff | 2 个 hunk：① `op_kernel/radius.cpp` **L2612–2626 → L2625–2645**（距离链换 FMA，净 +14 行注释 / +2 行代码 / −9 行）；② 同文件 **L1247–1260** 新增本地门禁 shim（`#if defined(FPGATE_LAND)`，真机不编） |
| 唯一变量 | **平方距离链的算子形态**：`Mul(d2)+Add(d2,tt)` → `MulAddDst(d2,tt,tt)`（D=2 一条、D=3 两条） |
| 影响格 | **只 c1 / c7（D=3）与 c8（D=2）**；c2 在 L2330 就被拒（见 §2）；ms 四格 `SMALL_US=0` ⇒ 模板不实例化（见 §3） |

## 0. 复现（全部本地，只读既有文件）

```
python -X utf8 -B build\v2202_suite\run_suite.py  v2335-us4-fma   # 34/34 PASS  ← ms key，只证"ms 没被碰"
python -X utf8 -B build\v2325_us_tu.py          v2335-us4-fma   # 34/34 PASS  ← µs key（SMALL_US=1），推翻末行"一次 Sort32 都没跑"属预期
python -X utf8 -B build\fma5_probe.py           v2335-us4-fma --c1   # 执行计数：c1 精确形状 80 次 / 307 200 lane
```

## 1. 唯一变量（逐字）

**文件**：`op_kernel/radius.cpp`，函数 `RadiusSmallDirect`（L2302 起），批次循环内。

改前（血统包 L2612–2626，8 条向量 op）：

```cpp
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(tt, tt, tt, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        Add(d2, d2, tt, (uint32_t)tl);
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            Mul(tt, tt, tt, (uint32_t)tl);
            PipeBarrier<PIPE_V>();
            Add(d2, d2, tt, (uint32_t)tl);
        }
```

改后（本包 L2634–2645，6 条向量 op）：

```cpp
        for (int32_t t = 0; t < rem; ++t) { Adds(d2[t * asw], c0, -yy0[t], al); }
        for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c1, -yy1[t], al); }
        PipeBarrier<PIPE_V>();
        Mul(d2, d2, d2, (uint32_t)tl);
        PipeBarrier<PIPE_V>();
        MulAddDst(d2, tt, tt, (uint32_t)tl);          // d2 = dx*dx + dy*dy（融合，单次舍入）
        if (DD == 3) {
            PipeBarrier<PIPE_V>();
            for (int32_t t = 0; t < rem; ++t) { Adds(tt[t * asw], c2, -yy2[t], al); }
            PipeBarrier<PIPE_V>();
            MulAddDst(d2, tt, tt, (uint32_t)tl);      // d2 += dz*dz（融合，单次舍入）
        }
```

- **D=3**：`3 Adds + 3 Mul + 2 Add`（8）→ `3 Adds + 1 Mul + 2 MulAddDst`（**6，−25%**），屏障 6→4。
- **D=2**：`2 Adds + 2 Mul + 1 Add`（5）→ `2 Adds + 1 Mul + 1 MulAddDst`（**4，−20%**），屏障 3→2。
- 两条 `Adds` 合并成一段（分别写 `d2`/`tt`，互不依赖），**省掉的那道屏障是顺带的，不是第二个变量**：
  改动前 `Adds(d2)` 与 `Adds(tt)` 之间那道屏障本来只隔"两个互不依赖的写"。
- `d2` 的**消费点未动**：L2647 之后仍是 `ignSame` 投毒（`GRID_FAR`）→ `SetFlag<V_S>` → `CompareScalar(d2 <= r2)`
  → `GatherMask` 压实 → 写回。**`d2` 只喂一个布尔，不进任何输出数值**（输出是点号/查询号）。

## 2. 定位过程：怎么确定 c1 走的就是这个函数（代码证据，逐条可核）

1. **host 分档**：`op_host/radius.cpp` L64–65
   `wide_axis = (n >= 8192) || ((m > 0) && (m * k >= 65536)); SMALL_US = wide_axis ? 0u : 1u;`
   c1 形状（任务书给定）`m=75 / k=32 / n=2048` ⇒ `m*k=2400 < 65536` 且 `n<8192` ⇒ **`SMALL_US=1`**。
2. **路由入口只有两处**（`grep RadiusSmallDirect` 全文件命中 6 行）：
   - `RadiusRunRange` L3496–3498：`if constexpr (SMALL_US) { if (RadiusSmallDirect<DD,FP16>(...)) return; }`
   - `KernelRadius::Process` L5955 起的快路：`if constexpr (SMALL_US) { ... }`，在 L6061–6065 直接
     `RadiusSmallDirect<3,true>(fa, q0, q1, 0, ze, 0, ze, true)`（`entryFull=true`）。
   ⇒ **两处都在 `if constexpr (SMALL_US)` 里**；ms 档 `SMALL_US=0` 时一个字都不实例化。
3. **c1 走的是 Process 快路**：`fastOK`（L5985–5991 逐字）
   `tvBx>=1 ∧ tvSpin==0 ∧ tvM<=1048575 ∧ tvN∈[64,2048] ∧ tvK∈(0,64] ∧ tvD∈{2,3} ∧ tvR>0 ∧ tvR2<=3.402823466e38f ∧ out 64B 对齐 ∧ x 32B 对齐`
   c1 八项全真；`kAli = ((tvK & 7)!=0) = false`（k=32）⇒ 不走 L6024 对齐闸；`nq` 段（L6039）
   `okEnt && (kAli || (nq<=16 && nq*fk<=1024))`：判题 `blockDim=20`、`m=75` ⇒ 每核 `nq≈3.75` ≤16 ⇒ 成立。
4. **函数内准入闸**：L2330–2333（见 §2 下方引文）对 c1：`!a.seg = true`（单批）⇒ 第一项成立；
   `n=2048∈[64,2048]`、`kk=32∈(0,64]`、`nq>0`、`entryFull=true` 使 `(kk&7)!=0` 这一项跳过、
   `r>0`、`r2` 有限、`m<2^24` ⇒ **全过**；L2340 `kk8==kk`（32）⇒ 只要求 `nq<=16`（✓）。
5. **函数体内只有这一条平方距离链**：在 `RadiusSmallDirect`（L2302–2917）内 grep
   `Mul(d2, d2, d2` / `Mul(tt, tt, tt` / `Add(d2, d2, tt`，命中**只有** L2634–2645（改后行号）。
   全文件其它同名链在 L127–131 / L529–536 / L670–677 / L1097–1104 / L3331–3382，**都不在这个函数里**
   （L3331 那处在 `RadiusRunRange` 的厚路径里）。
6. **判题 c1 的实测算术段正是这 8 条**（任务书给定：算术+比较 = 1.51 µs / 21.2%，0.048 cycle/lane、lanes 饱和）
   ⇒ 删 2 条 = 理论 −25%（≈ −0.3~0.4 µs），**与代码结构自洽**。

### 2.1 逐格结论（这一炮到底动谁）

| 格 | SMALL_US | 走 `RadiusSmallDirect`？ | 本包影响 |
|---|---|---|---|
| **c1** | 1 | **是**（Process 快路 L6061 `<3,true>`） | **D=3：2 条 MAD，−2 op** |
| c2 | 1 | **否**：`seg ∧ bx>1` 在 L2330 被拒（`segA=false`）⇒ 落 `RadiusRunSegVec` | **零**（见 §2.2） |
| c3/c4/c5/c6 | **0** | **否**（编译期不实例化） | **零机器码**（见 §3） |
| **c7** | 1 | **是**（同 c1，D=3 fp16） | **D=3：2 条 MAD** |
| **c8** | 1 | **是**（`bx==1` 过 L2330 第一项） | **D=2：1 条 MAD**（`k%8!=0` 时靠 Process 的 `entryFull=true` 跳过 L2331 的 `kk&7` 项，再受 `tot8<=1024` 约束） |

### 2.2 ⚠️ 必须报给 lead 的一条偏差：**c2 不在这一炮里**

任务书写"µs 四格 = c1/c2/c7/c8，D=2 链 5→4"。但血统包 `v2323` 的唯一变量正是 **`segA=false`**（L2327），
它把 `seg ∧ bx>1`（= c2）**故意赶回** `RadiusRunSegVec`（判题读数：`segA=false` 时 c2 7.07/6.60 vs `segA=true` 全 ≥7.10）。
⇒ 本包 `RadiusSmallDirect` 对 c2 **L2330 直接 `return false`**，c2 的算术根本不在这段代码里。
**本包的 D=2 分支实际只服务 c8。** 若 lead 要同时覆盖 c2，必须在 `RadiusRunSegVec` 里再找一条距离链、**另开一炮**，
不能在本包里顺手改（那会变成第二个变量，且 c2 的 6.60 是当前全仓最低读数，不能拿它当试验田）。

## 3. 为什么 ms 四格机器码零影响（逐格论证）

- c3/c4/c5/c6 的 `SMALL_US=0`（host L64–65：`n>=8192` 或 `m*k>=65536`）。
- kernel 里 `RadiusSmallDirect` 的**全部调用点**只有 L3497 与 L6061–6065，**两者都在 `if constexpr (SMALL_US)` 作用域内**
  （L3496 / L5955）。`SMALL_US=0` ⇒ 这两个分支被丢弃 ⇒ 模板**不被实例化** ⇒ 函数体（含本包改动）不进那个 TU 的机器码。
- 连带的本地 shim（L1247–1260）也在 `#if defined(FPGATE_LAND)` 里，**真机编译根本不定义该宏**。
- ⇒ ms 四格的"不变"是**编译期结构保证**，不是实测；本地 `run_suite`（ms key）34/34 只是"没在别处写坏"的**必要条件**，
  对 ms 时间**零鉴别力**（这点必须诚实写在 §7）。对照：`build/v2325_us_tu.py` 把同一套 34 用例改成 `SMALL_US=1`
  来**真跑**被改的代码——它才是这一炮的语义门禁。

## 4. API 真机先例（逐字同形，不是自己发明的调用式）

`MulAddDst(dst, src0, src1, count)` = **`dst = dst + src0*src1`**（in-place 融合乘加，count 重载）。

| 出处 | 行 | 写法 |
|---|---|---|
| `refs/others/code/op_kernel/pinv_stable.h` | **L409** | `MulAddDst(tileHigh[first * stride], batchU, batchH, rows * stride);` ← **4 参数 count 重载，与本包同形** |
| `refs/others/code/op_kernel/linalg_pinv.cpp` | L80 | 6 参数 mask/repeat 重载：`MulAddDst(dst, s0, s1, width, n, {1,1,0,pitch/8,0,pitch/8})` |
| `refs/others/code/op_kernel/pinv_compact.h` | L216 / L229 / L368 / L381 / L535 | 同上 6 参数重载 |
| `refs/others/1_submission_1060506pinv/...` | 同文件 | 提交号 **1060506** 的实物副本（同一份代码，真机跑过） |

语义与 pinv 的用法完全一致：`tileHigh` 行做 `row = row + batchU*batchH` 的消元更新。
`ops/radius/` 现有包内 `MulAddDst` / `Axpy` 命中 **0** ⇒ 本仓这条 API 是**首次进 radius**，没有"本算子自己的先例"。

## 5. 舍入影响分析（唯一可能改变的行为）

- 改前：`t = dx*dx`（舍入 ①）→ `d2 = t + dy*dy`（舍入 ②）；D=3 再对 `dz` 重复一次。
- 改后：`d2 = fma(dx,dx,d2)`（**单次舍入**）；D=3 再 `fma(dz,dz,d2)`。
- 两次舍入与单次舍入的差 **≤ 1 ulp（fp32 ≈ 相对 2⁻²⁴）**，且**符号不定**（可能 ±，也可能相等）。
- **唯一被它影响的判据是 `CompareScalar(..., a.r2, CMPMODE::LE, ...)` 产生的布尔掩码**
  （整批 `rem>=2` 走 L2665 一条 `tl` 长；`rem==1` 走 L2677 每查询 `al` 长）；
  `d2` 不写进输出、不参与计数、
  不参与排序（`first-K` 按**扫描序**截断，与距离大小无关）。⇒ 一次翻转的后果只有两种：
  ① 该点从`命中`变`未命中`（行里少一项，后续命中整体前移一槽）；
  ② 反向（多一项）。
  两者都会让该 query 的 `(j, 查询号)` 序列与 golden 不同 ⇒ **只要翻转落在"该 query 的前 K 个命中"之内，就是 WA**；
  落在第 K 个命中之后则**输出逐字节相同**（行已截断，多/少一个远处命中看不见）。
- **量级**：判题每格 `m·n` 次比较（c1 ≈ 75×2048 ≈ **1.5e5**）。若 `d2` 在 `[0,r2]` 上近似均匀，
  `P(|d2−r2| < 1 ulp) ≈ 2⁻²³ ≈ 1.2e-7` ⇒ 每格期望翻转 **≈ 0.018 次**；再乘"落在前 K 命中内"的比例
  （稀疏判题数据命中率 10~20%，K=32 ⇒ 约 `32/300 ≈ 0.1`）⇒ **每格约 0.2% 概率出 WA**，三格合计 **≈ 0.5%**。
- ⇒ 两种结果都有信息量：
  - **8 格 `precision_ratio` 全 1**：`AGENTS §0.2` 的"**必** WA"被**证伪**（至少不是必），
    但这个样本只有约 99.5% 的把握"没踩上"，**不能反推成"零风险"**；
  - **任一格 < 1**：那条禁令第一次拿到**实测依据**，从此永久关闭，且本包整体回滚。
- ⚠️ **本包不做任何"末位校正/加 eps"的补偿**：那会引入第二个变量，也违背"只换算子形态"的初衷。

## 6. 预登记判据（发炮后照此判，不许事后改）

1. **主判据（唯一）**：判题机返回的 8 格 `precision_ratio`。
   - **任一格 < 1** ⇒ 「FMA 融进 `d2` 必 WA」**成立（实测）**，本包永久回滚、该方向闭线；
   - **8 格全 = 1 且 8/8 Pass** ⇒ 「必 WA」**被证伪**（这是首次实证），下一步才允许谈"扩到 ms 四格 / c2 的臂"。
2. **性能判据（次要）**：c1 / c7 应各降 **0.3~0.4 µs**（算术段 1.51 µs 的 25%）；c8 降幅更小；c2 必须**逐字节不变**
   （不在本包路径上，若 c2 动了 ⇒ 说明有别的东西被碰，先查代码）。
   折算均分 **+0.2~+0.4**，**低于 +0.5 发炮门** ⇒ 这一炮的价值是判据 1，不是分数。
3. **反证条件**：若 c1/c7 降幅 < 0.1 µs 而 `precision_ratio` 全 1 ⇒ `MulAddDst` 在 910B 上**没融合**
   （等价于 mul+add 两条 op），本包按"零收益"退役，但**不**据此恢复"必 WA"结论。

## 7. 本地门禁结果与它们各自**不能**证明什么

| 门 | 结果 | 能证明 | **不能**证明 |
|---|---|---|---|
| `build/v2202_suite/run_suite.py v2335-us4-fma` | **34/34 PASS**（Sort32>0 的 11 个用例、b40 的 12 个 CSR 用例全过） | ms key + 全部厚路径没被写坏 | 被改的模板**一次都没实例化** ⇒ 对 FMA 零覆盖 |
| `build/v2325_us_tu.py v2335-us4-fma` | **34/34 PASS**，末行 `RESULT: FAIL（一次 Sort32 都没跑…）` = **µs key 的结构性预期**（脚本头已写明） | 改后的 `SMALL_US=1` TU 能编译、34 用例逐字节对拍全过 | 对精度**零信息**：本地 shim 用两次舍入（见下） |
| `build/fma5_probe.py v2335-us4-fma --c1` | `FMA5 mad_calls=80 mad_lanes=307200`，用例 `c1-real-d3k32-f16 b20 PASS` | **c1 精确形状（m=75/K=32/D=3/fp16/n=2048/r=2.08，bn=20）真的执行了 80 次 MAD**（75 查询 ×2 MAD ×2048 lane） | 同上：只是执行计数，不是精度 |
| `build/fma5_probe.py v2335-us4-fma`（全套） | `c7-d3k8-f16 b40 PASS` 行前 `mad_calls=80 mad_lanes=192000`；其余 33 例 0 | 改动在 b40 判题拓扑下也真跑（AGENTS §9⑳ 的要求） | 其余用例没进 `RadiusSmallDirect`（n>2048 等），属构造性 |

**本地 shim 的硬限制（必须写在最显眼处）**：`build/research/2dtile/shim2dt.h` 只实现 `Add/Sub/Mul`，
没有 `MulAddDst`。本包在 `op_kernel/radius.cpp` **L1247–1260** 加了一个 `#if defined(FPGATE_LAND)` 的 CPU 版：

```cpp
inline void MulAddDst(LocalTensor<float> dst, const LocalTensor<float> &s0,
                      const LocalTensor<float> &s1, uint32_t count)
{
    for (uint32_t k = 0; k < count; ++k) {
        const float v = s0.GetValue(k) * s1.GetValue(k);
        dst.SetValue(k, dst.GetValue(k) + v);     // 先乘（舍）再加（舍）= 与改前逐位相同
    }
}
```

⇒ **本地门禁只能证公式等价，不能证单次舍入的后果**。这是**故意的**：若让 shim 也单次舍入，
34/34 就会变成"本地 FMA 精度判决"，而它既不是判题数据、也不是判题 golden。
真正裁决只在判题机 `precision_ratio`。

静态体检（本包）：`CRLF=0`、`BOM=无`、4 文件 `368 285 B`；`currentWorkspace[0]=0` 所在 `op_host` **md5 未变**；
无 `PRINTF`/`getenv`/`unsigned↔float`；新增 shim 只在 `FPGATE_LAND` 下可见，不触发 `PRINTF` 类禁令。

## 8. 没确认的每一条（[UNVERIFIED] 清单）

1. **`precision_ratio` 全 8 格**：本地测不了（判题机专属）——这正是本炮目的。
2. **`MulAddDst` 是否单次舍入**：`refs/` 只有用法先例，**没有官方文档逐字证明它是 fused**；若它是 mul+add 实现，
   本包 = 零收益 + 零精度变化（§6 反证条件 3）。
3. **0.3~0.4 µs 的降幅**：纯模型账（删 2 条 op，按 c1 算术段 1.51 µs/8 op 线性外推），**无真机读数**。
4. **`MulAddDst` 的 mask/`isSetMask` 默认行为**：本地无此语义，真机也是首次在 radius 用；若默认 `isSetMask=true` 在
   大 `count` 下多花一条 `SetMask`，收益会缩水（预期 ≤0.05 µs，未测）。
5. **c2 不受影响**（§2.2）是**代码事实**，不是读数；若 lead 期待 c2 也变，本包**不兑现**。
6. **ms 四格"机器码零变化"**：由 `if constexpr` 结构推得，**未做 .o 级字节比对**（本地无同版 CANN 工具链）。
7. **`tl` 很小时（rem=1、单批）的真实吞吐**：本地只证明语义；`tl < 64` 时掩码/尾巴开销占比未知。
8. **cadence / I-cache**：净 +14 行注释（**注释不进二进制**）+ 真机 6 op vs 8 op；体积税按 §5.5 应≈0，未测。
9. **判题数据密度**：§5 的 0.5% 估算用了"命中率 10~20%、K=32"两个假设；真实 c1/c8 的命中数未知。
10. **c8 的 `k` 具体值**：只知道 `k<64` 且 `k%8!=0` 档存在；`tot8<=1024` 是否恒过未证（c8 `m≈28`、`bn=20` ⇒ 每核 nq≈2，
    应过，但没读数）。

## 9. 边界

- 只新建 `ops/radius/v2335-us4-fma/**` 与 `build/fma5_probe.py` / 两个 `build/fma5_*.log`；
  **未改**任何既有包、`build/` 既有脚本、`tools/`、`docs/`、`refs/`、`data/`、`.secret/`、`AGENTS.md`。
- **无 `git` 写操作、无 `submit`、无发炮**；`sid` 保持「未发」。


---

# 判题判决（2026-12-03 19:35，判题机实测）

**sid `6b11536185ad43bbe080b535`，8/8 Pass，`precision_ratio` 全 8 格 = `1`，衍生均分 38.83（当日新高）。**

| 格 | 本包 | 父包 `v2323-v2202-best` | Δ |
|---|---|---|---|
| c1 | **7.170** | 7.350 | −0.180 |
| c2 | 6.683 | 6.990 | −0.307（**本包未覆盖 c2**，窗口/基线漂移） |
| c3 | 64.311 | 65.289 | −0.978（未覆盖） |
| c4 | 422.002 | 415.340 | +6.662（未覆盖） |
| c5 | 196.424 | 199.711 | −3.287（未覆盖） |
| c6 | 187.501 | 187.094 | +0.407（未覆盖） |
| c7 | **7.177** | 7.077 | +0.100 |
| c8 | **6.917** | 7.063 | −0.146 |

## 判决 1（主结论）：「FMA ⇒ 必 WA」**被证伪**

`AGENTS §0.2` 的禁止条款逐字是「FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）」。
本发是该禁令**全仓第一次判题实测**：8 格 `precision_ratio` 全部恰为 `1`，8/8 Pass。

⇒ **`MulAddDst` 在本算子所有 8 个用例上精度干净，可以用。**

⚠️ **必须同时记下的边界**（否则会把"这一格过了"讲成"永远安全"）：
- 本发只改 **D=3 薄路径（c1/c7）与 D=2 薄路径（c8）**；c2 **未被覆盖**（见 `fma5_REPORT.md` §6：
  `segA=false` 令 `seg ∧ bx>1` 在 L2330 提前 `return false`，c2 落回 `RadiusRunSegVec`）。
- ms 四格（c3/c4/c5/c6）**编译期不实例化 `RadiusSmallDirect`**（`SMALL_US=0`），其 `precision_ratio = 1`
  是**未改动的旧路径**给的，**不构成 FMA 在 ms 路径上的证据**。
- 判题 golden 是「first-K 按扫描序截断」⇒ 舍入只可能通过 `d2 <= r2` 的边界翻转致命。
  本发 1.5e5×3 次比较里一次翻转都没发生（概率约 0.5%），**这是一次通过，不是风险为零**。
  ⇒ 后续把 FMA 推到 ms 四格时，必须**另发一次**并各自看 `precision_ratio`，不许引用本发的"全 1"。

## 判决 2：性能收益在噪声边界内，**不能声称兑现**

c1 −0.180 µs、c7 **+0.100** µs（同一分支！）。两条符号相反 ⇒ 按 `AGENTS §0.6`
（c1 重复性 ±0.05 / c7 ±0.15）读，**c1 的 −0.18 是 3.6 倍重复性、c7 的 +0.10 在噪声内**，
净效应约 **−0.04 µs ≈ 0**，远小于模型账预期的 −0.3~−0.4 µs。

⇒ 两种解释并存，**本发无法区分**：
1. `MulAddDst` 在硬件上不真融合（`fma5_REPORT.md` §10-② 已预警："若按 mul+add 实现则零收益零精度变化"）；
2. 真融合，但算术段本就 lane 撑满（0.048 cycle/lane），省 2 条 op 只省了指令发射、没省 lane 周期。

**无论哪一种，结论相同：c1/c7 的算术段不能再靠"减 op 条数"获利，6 条就是终点。**
⇒ 算术段要动只剩**减 lane**（空间剪枝），或换公式（现在没必要了，FMA 已合法但也没收益）。

## 判决 3：38.83 不能当成 FMA 的功劳

8 格里只有 3 格被改动，其中 1 格（c7）变差、2 格（c1/c8）小幅变好，合计贡献约 **−0.02 µs 量级**。
均分从 38.19（`v2323`）到 38.83 的 **+0.64 主要是窗口**（`c2` 未改动却 −0.307、`c5` 未改动却 −3.287）。
⇒ **报账口径：本发 `+0.64` 不得记在 FMA 头上**；FMA 的性能价值记为 **0（不可分离）**，
其价值是**解除了一个禁止项**，留给后续设计使用。

---

# ## 0 —— Step 0 五问五答 + A 桶判决（2026-12-04 16:2x，**只读，唯一变量 = 无改动**）

> 本包 = `v2335-us4-fma` 的**整目录逐字节副本**，四文件 md5 与父包全同（见 §0.6）。
> **没有改任何一行**：原计划的两条动作（A 桶拆价、B 桶 `NB=4096`）都被下面的算术与既有判题读数否掉，
> 故按交接约定交「不达标 / 封顶证明」，不发炮、不留半成品。详细证明见 `build/c3cap/C3_CAP_1204.md`。

## 0.1 Q1 · 每类向量算子的条数（按 `n/64`、`n/2048` 推，行号 = `op_kernel/radius.cpp`）

| 类 | 原语 | 行 | 每次调用 lane | 每对 | 每查询(8.65 对) | 每核 |
|---|---|---|---:|---:|---:|---:|
| 算术链 | `Adds/Mul/Adds/Mul/Add` | L1096–L1100 | `al`=2048 | 5 | 45 | 405 |
| 比较 | `CompareScalar` | L1106 | `al` | 1 | 9 | 81 |
| 压实 | `GatherMask` | L1113 | `nvu` | 1 | 9 | 81 |
| 解交错（块级） | `Cast` + 2×`GatherMask` | L1031 / L1043 / L1046 | 4096 / 2048 | — | 3.1 | 27 |
| 铺底（每 `QM` 块） | 2×`Duplicate` | L978 / L979 | `2·nslot` | — | — | 2/轮 |
**⇒ 7 条/对、567 条/核（对）+ 27 条/核（块级）= 594；报告的 577 = 567 + 建表/铺底 10（未计 2 条解交错）。**

## 0.2 Q2 · 10 523 cycle/查询的逐项分解（`115 760/核 ÷ 81 对 = 1 429` 为全账口径，机身口径 `1 124/对`）

| 项 | 量/查询 | 单价 | cycle/查询 |
|---|---|---:|---:|
| 5 条算术（L1096–L1100） | 45 条 | 143 | 6 435 |
| `CompareScalar`（L1106） | 9 | 143 | 1 287 |
| `GatherMask` 压实（L1113） | 9 | 143 | 1 287 |
| 解交错 3 条/块 ÷ 8.65 | 3.1 | 143 | 443 |
| 每对 UB 标量（`qy0/qy1/qct/qfl` 取 + `qct/qfl` 存） | 9×6 | 7.4 | 400 |
| 逐命中（~7/对 ⇒ 63）取 0.5 次 + 存 2 次 | 63 | ~11 | 693 |
| `a.y` GM 标量读（fp16，2/查询） | 2 | 73 | 146 |
| 建表 / 铺底摊 | — | — | ~90 |
| **合计** | | | **10 781** |

**对 10 523 的偏差 +2.5 %（在 ±10 % 内，账是平的）。** ⚠️ 唯一敏感项是「143」这个均价：
若按 §0.3 的**分价**（源就绪 73 / 等写回 143）重算，算术桶从 9 009 降到 6 729，合计 8 501（−19 %），
**而机身实测 1 124/对正好落在 861（分价模型）与 1 058（全 143）之间** ⇒ 见 §0.3 的判决。

## 0.3 Q5（取代原 Q5）· 领队的「翻循环序」猜想：**源码证伪**

- **现行嵌套 = 外层点块（L1006 `for nbase`）、内层查询（L1087 `for q`）**；`DataCopy`（L1028）、`Cast`（L1031）、
  两条解交错 `GatherMask`（L1043/L1046）**全部在 L1087 之前**，即**每块一次、被 8.65 条查询共享**。
- ⇒ 「载入 + fp16→fp32 解交错被每条查询各付一次」**不存在**；翻成「查询外、点块内」反而让块拷贝
  从 9 次/核涨到 ~78 次/核（`build/c3arm_REPORT.md` §4.1 已判同结论）。**该方向收益 = 0，且为负。**
- 解交错真实代价：`Cast` 4096 + 2×`GatherMask` 2048 = 105 216 lane/核 = 全 lane 的 **8.1 %** ⇒ ≤ 2.4 µs，**已是一次性**。
- **3.0× 的来源不是重复载入，而是单价**：c3 实测 **0.0801 cycle/lane**（= 2.26 × 紧凑循环价 0.0355），
  倍数来自**每个原语一次 UB 往返**（`LocalTensor` 语义），不是依赖链、不是重复读。

## 0.4 A 桶判决（71.3 %）· 「链外 3.4 条只值 73」= **不成立**

逐条依赖图：`L1096 → L1097 → L1100 → L1106 → L1113`（5 级关键路径），链外只有 **2** 条：`L1098`（根，源就绪）、
`L1099`（等 `L1098`）。**6 条 RAW 边 E1..E6 每条都消费上一条结果 ⇒ 重排删不掉任何一条**；`L1098` 不读链 A 的产出
⇒ 它**现在就已经不等 `L1097` 的写回**。⇒ 把链外前移的模型收益 **Δ = 0**（分价模型 861/对 ⇒ 机身残差仅 2.8 %，
报告的「未归因 12.6 %」正是「全按 143 计价」的余项，**同一笔钱不能领两次**）。
⇒ **A 桶没有任何「少于 143」的可兑现项；`143 ≈ 2048 lane × 0.0697`，A 桶就是 lane 价本身。**

## 0.5 Q3 / Q4 · 块扫描与每查询固定价

- **Q3**：`RadiusGridScan<2,true>` 真的把 9 个点块全走完（`h < k` ⇒ `remain` 从不清零、无早退），
  `rot` 两段（L1003）在 `head = 0` 时段 2 恒空；**无 `n` 切分**（`al = ceil(valid/64)*64`，尾部 1 131→1 152 lane）。
  每块固定税 = `DataCopy` + `Cast` + 2×`GatherMask` + 2 次 `SetFlag/WaitFlag` + 尾毒 ⇒ **9 × ~1 317 = 11 853 cycle = 10.2 %**（B 桶）。
- **Q4 · 每查询的 `n` 无关固定成本 = 约 400–500 cycle（3.8–4.8 %）**，明细：2 次 `a.y` GM 读 146 + `qy0/qy1/qct/qfl`
  初始化 4×7.4 + `qct` 回写 7 + 铺底 2×`Duplicate`/8.65 ≈ 40 + 建表 2 040/8.65 ≈ 236。**远小于 5 000 ⇒ 不是摊销问题。**
- **Q5'（原第 5 问）重复读/重复造掩码**：点读每核一次（70 048 B/核 ⇒ ≈4.3 µs @650 GB/s，非带宽界）；掩码每对造一次
  （`CompareScalar` 2 048 bit），**无重复构造**；`ix` 表每轮 `qbase` 建一次、9 块共用。**⇒ 无重复。**

## 0.6 交付状态（本包 = 未改动对照包）

- 四文件：`op_host/radius.cpp` 22 801 B、`op_kernel/radius.cpp` 340 492 B、`op_kernel/radius_tiling.h` 1 562 B、
  `op_kernel/tiling_key_radius.h` 3 430 B ⇒ **合计 368 285 B < 390 000**；`workspace` 仍 0；
  三个必须同父的文件 md5 与父包全同（`3A9117F4…` / `1036A150…` / `AFADA4AE…`），`op_kernel/radius.cpp` 亦未改。
- **不发炮**（预登记反证线：本方向模型收益 = 0，判题只会 ≥ 64.311）。
