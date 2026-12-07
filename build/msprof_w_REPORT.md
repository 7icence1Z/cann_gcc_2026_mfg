# c4 的 418 µs：多少是「写回」，多少是「计算」—— msprof 实测分解

- 生成：2026-12-03 17:34–17:52（+08:00）｜执行者：`msprof-w`
- 仪器：`/usr/local/Ascend/cann-9.2.1/bin/msprof op`（msopprof，`--aic-metrics PipeUtilization`）
- 被测包：`ops/radius/v2323-v2202-best`，**传上去一字未改**，`op_kernel/radius.cpp` md5 = `2dff59733beba102f561d204fe553cd0`
- 全部读数文件落盘在远端 `/workspace/msprof/out/<tag>/OPPROF_*/{OpBasicInfo.csv,PipeUtilization.csv}`，日志 `/workspace/msprof/logs/<tag>.log`

## 0. 一句话答案

**c4 的 418 µs 里，「写回」（MTE3 / 输出落盘）只占 2.8%；「计算」占 ~100%（AIV VEC 54.2% + 标量 47.2%，两者在同一条 AIV 上交替占满）。**
⇒ **不是写回主导。** 写回整条删掉，c4 最多只能快 2.8%（418 → ~406 µs），**4× 的梦在这个方向上是死的**。

## 1. 机器与口径（必须先看这张表，否则下面的数会被误读）

| 项 | 本机（实测） | 判题机（对比） |
|---|---|---|
| SoC | **Ascend910B2**（`op_basic_info.txt`: `Run Soc Version=Ascend910B2`） | 910B4 |
| AIV 核数 / `Block Dim` | **48 / 48（未钳到 40）** | 40 / 40 |
| CANN | 9.2.1 | — |
| 主频 | `Current Freq=1800 / Rated Freq=1800`（只记录，不做 cycle⇒µs 换算） | — |
| c4 走哪条臂 | `num_cores_aiv==48 ≠ 40` ⇒ host `csr_shaped=false` ⇒ **非 CSR 臂**（`Tile4Scan`/`UbDirect` 族） | **CSR 臂** |

- **两条机器纪律的落点**：`blockDim` 没有被钳到 40，**每核查询数 `ceil(22272/48)=464`**（判题机 40 核是 557）。**所以下表一律报「比值」与「达成 GB/s」，不把本机 µs 当判题机 µs。**
- 分母口径：`aiv_*_ratio` 的分母是**该核的 `aiv_time`**，不是 `Task Duration`。本文两个数都给了：
  `ratio`（原始字段，逐字照抄）与 `time ÷ Task Duration`（跨机可比的那个）。

## 2. c4 原始读数（m=22272, K=64, n=20000, D=2, fp32, r=2.82, 48 核）

`Task Duration = 531.000 µs`｜输出 `2·m·K·8 = 22 806 528 B = 22.81 MB`｜`verify=PASS 0/2850816`｜host 事件计时 median 542.220 µs

| 量 | `*_time(us)` mean | `*_ratio` mean | `*_ratio` 最忙核 | **time ÷ Task Duration** |
|---|---|---|---|---|
| `aiv_time` | 404.1524 | — | 528.7156 | 76.1%（最忙核 99.6%） |
| **`aiv_vec`（计算）** | **208.2731** | **0.5125** | **0.5947** | **39.2%（最忙核 54.2%）** |
| `aiv_scalar`（标量，AIV 上） | 197.7948 | 0.4922 | 0.5408 | 37.2%（最忙核 47.2%） |
| `aiv_mte2`（读入） | 7.9386 | 0.0196 | 0.0303 | 1.5% |
| **`aiv_mte3`（写回）** | **10.7422** | **0.0265** | **0.0294** | **2.02%（最忙核 2.80%）** |
| `aiv_mte3_active_bw` | 41.2188 GB/s | — | 48.7999 | — |
| `aiv_scalar_mte3_stall` | 0.5699 | — | 5.6161 | 0.1% |

- **写回：计算 = 2.8% : 101.4%**（最忙核口径，两个 ratio 在同一条 AIV 上交替，故合计≈100%）。
- **「等写回」造成的停顿**：`aiv_scalar_mte3_stall_time` 全核均值 **0.57 µs（0.1%）**，最坏核 5.62 µs（1.1%）⇒ 连「被写回卡住」都几乎没有。
- 达到的写入速率：`22.81 MB ÷ 531.000 µs = **42.95 GB/s**`（本机，48 核）。`aiv_mte3_active_bw` 只有 41.2 GB/s ⇒ **MTE3 自己的峰值也只有 41 GB/s 量级，且它只被用掉 2.8% 的时间** ⇒ 写回既不慢也不忙，它在闲着。

## 3. c6 原始读数（m=43264, n=6144, D=2, fp32, r=1.80, 48 核）

| tag | K | Task Duration | 输出 | `vec_ratio` | `scalar_ratio` | `mte2_ratio` | **`mte3_ratio`** | `mte3_time` mean | **mte3 ÷ TD** | 达成 GB/s | verify |
|---|---|---|---|---|---|---|---|---|---|---|---|
| c6k16 | 16 | **629.160** | 11.08 MB | 0.4398 | 0.5884 | 0.0115 | **0.0076** | 4.7209 | **0.75%** | 17.60 | PASS |
| c6k31 | 31 | **182.720** | 21.46 MB | 0.5288 | 0.4525 | 0.0606 | **0.1366** | 23.2807 | **12.74%**（最忙核 16.35%） | 117.46 | PASS |

## 4. 两条独立对照 —— 都反证「写回主导」

**(a) c4 `k=64 → 32`（输出量砍半）**：`Task Duration` **531.000 → 544.040 µs（+2.46%，变慢）**，输出 `22.81 → 11.40 MB（−50%）`。
⇒ 输出字节数砍掉一半，时间**没有下降**（在同机噪声 ±1% 之外还略升）⇒ **写回不是瓶颈**。

**(b) c6 `k=16 vs 31`（输出量翻倍）**：输出 `11.08 → 21.46 MB（+93.8%）`，`Task Duration` **629.160 → 182.720 µs（−70.96%）**。
⇒ **输出翻倍、时间反降到 0.29×** ⇒ 写回主导被当场证伪。
⚠️ 口径披露：这一对**同时换了算法臂**（`k=31` 命中 `kW` 档：`k&7 != 0 ∧ D=2 ∧ fp32 ∧ n<=8192`，host 放行、kernel 有独立 staging 门），
所以它**不能**用来给"k 的纯线性"定标；但它对"输出体积是不是限速项"这个问题是**干净的否定证据** —— 输出更多反而快 3.4 倍。

## 5. 判题机拓扑复刻（CSR @ 40 核）：**本机不能，507035 崩**

判题机 c4 走 CSR 臂（host 门 `num_cores_aiv == 40`）。为拿到那一支，我新建了 `build/msprof_csr40/`（**原包不动**，只改 host 两处：
`num_cores_aiv == 40 → >= 40`、`wide_axis` 时 `block_dim = 40`），重新 msopgen + build（`BUILD_RC=0`）+ 私有安装后跑同一发 c4：

```
RUN rc=507035 verify=SKIP
MSG: EZ9999 ... fftsplus aivector error, core id is 0, error code = 0x4000000000000000,
     vec error info: 0x11000000bd, mte error info: 0x1c0600000a
```

⇒ **CSR 臂在 910B2 上 bn=40 时确定性地起不来**（vector core exception，形状同 AGENTS §4.1 的 32 B 写粒度类）。
⇒ **判题机 c4 真正跑的那条臂，本机测不了。** 下面第 6 节的所有判题机口径换算，**都建立在"两支臂的 MTE3:计算比值相同"这个假设上**，这是我这份报告最脆的一环，见第 7 节。

## 6. 换算到判题机口径（**条件结论，取决于第 7 节那条假设**）

- c4 判题机 `415.340 ~ 418.085 µs`：按本机最忙核比值 **写回 ≈ 11.7 µs（2.8%）、计算 ≈ 406 µs（97%）**。
- c6 判题机 `187.094 ~ 189.44 µs`：若 k=31（本机 182.720 µs，**与判题机 187 只差 2.4%** —— 48 vs 40 核还能贴这么近，
  只能当 **k=31 的旁证**，不当证明），
  则写回 ≈ 24 ~ 31 µs（13~16%）、计算 ≈ 158 ~ 165 µs。若 k=16，写回 ≈ 1.4 µs（0.75%）。
- **"输出字节不变、只提高 MTE3 效率"这条路的收益上限**：c4 **+2.8%**、c6(k=31) **+16%**。**不是 4×，也不是 2×。**

## 7. 我自己最可能错的一条结论 + 反证条件

**结论**：c4 的时间花在 AIV 的向量+标量操作上（VEC 54%、标量 47%），写回只占 2.8%。

**它最可能错在哪**：我量的是**非 CSR 臂**（48 核），而判题机走 **CSR 臂**（40 核）。若 CSR 臂的时间结构完全不同
（例如 CSR 把查询压成一次全局索引构建、只剩落盘），那 2.8% 这个数**不适用于判题机那 418 µs**。

**反证条件（可判定）**：把同样的 msprof 打在**判题机 40 核的 CSR 臂**上，
- 若 `aiv_mte3_time ÷ Task Duration > 0.40` ⇒ 我这份结论作废，写回假说复活；
- 若 `aiv_mte3_time ÷ Task Duration < 0.10` ⇒ 结论在判题机上也成立，写回方向可以整条关闭。
- 旁证（本机可做、未做）：`build/msprof_csr40/` 只要把那处 32 B 写对齐修掉能跑起来，就能在本机补上这一格。

## 8. 复现命令（远端，全部在 `/workspace/msprof/` 下）

```
bash /workspace/msprof/msprof_build.sh /workspace/msprof/src        /workspace/msprof/v2323
bash /workspace/msprof/msprof_install.sh /workspace/msprof/v2323
bash /workspace/msprof/msprof_case.sh kick  /workspace/msprof/v2323 22272 64 20000 2 2.0 fp32 c4
bash /workspace/msprof/msprof_sum.sh /workspace/msprof/out
```

`msprof_case.sh inner` 的真实动作 = numpy oracle3 → `driver2`（5 reps，host 事件计时，只做交叉核对）→
`msprof op --output … --aic-metrics PipeUtilization --launch-count 1 --warm-up 3 driver2 …`。

## 9. 已经排除的解释（免得后人重做）

- **不是"写端队列满"**：`aiv_scalar_mte3_stall` 0.57 µs / 0.1%。
- **不是"读入慢"**：`aiv_mte2` 1.5%（最忙核 2.3%）。
- **不是"输出体积"**：两条 k 对照（第 4 节）双向反证。
- **不是"核没跑满"**：`aiv_time` 最忙核 = 528.7 ≈ `Task Duration` 531.0 ⇒ 关键核全程在跑；均值 404 只是**负载不均**（最短核约 245 µs），
  但 `Task Duration` 由最忙核决定 ⇒ 报比值一律用**最忙核**，用均值会低估计算占比。
