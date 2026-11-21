# C2UB — cube 出参能否直接进 UB？能不能压到 1 B/pair？

硬件 CANN 9.2.1 / 910B3（`dav_c220`）。探针在 devlab 真机跑（`bisheng` 直编 + 头文件逐行读 + `FixpipeQ8` op 真跑）。
**没有一炮判题机读数。** 标 `[V]` = 头文件或真机逐字核过；标 `[U]` = 未跑或为仿真，给预期值 + 反证条件。

## §1 API 面：L0C 出参只有 GM 与 L1 两个真出口，int8 走 GM 是**实数**

| 事实 | 证据 |
|---|---|
| 结构体 | `asc/include/basic_api/kernel_struct_fixpipe.h:84` `struct FixpipeParamsV220` |
| 量化模式字段 | `:134` `QuantMode_t quantPre = QuantMode_t::NoQuant;` |
| **标量乘子字段** | `:135` `uint64_t deqScalar;`（**无默认值、未初始化，必须显式赋值**） |
| ReLU / 通道拆分 | `:140` `bool reluEn = false;` `:141 uint8_t unitFlag;` `:142 bool isChannelSplit;` |
| 标量量化分派（L0C→**GM**） | `asc/impl/basic_api/dav_c220/kernel_operator_fixpipe_impl.h:246` → `:249 SetQuantPreImpl(fixpipeInfo.deqScalar)` |
| 分支成员 | `DEQF16`(f32→f16) / **`QF322B8_PRE`(f32→int8)** / `REQ8`(int32→int8) |
| v2 全模式分派 | `.../dav_c220/kernel_operator_fixpipe_v2_impl.h:439,444,449,454,459,464,469,474,479`；`:464 = QF322B8_PRE`，每支都真调 `copy_matrix_cc_to_gm` |

**🔴 乘子只能取 2 的幂 —— 原因找到了（这条最值钱）。** `kernel_operator_fixpipe_impl.h:248`（v2 同在 `:222`）：

```
// deq factor of uint64 bits describe: bits[31:13] is deq value of fp32,
```

`deqScalar` 是 **fp32 位型但只保留 `bits[31:13]`** = 符号 1 + 阶码 8 + **尾数高 10 位**。
⇒ `2^n` 尾数恒 0 ⇒ **精确无损**；非 2 的幂被截到 10 位尾数（相对误差可到 2^-11）。
所以 `n = floor(log2(0.25/err))` 取整后以 `2^n` 喂进去，是硬件唯一能无损表达的乘子 —— 三态方案的算术与头文件对上。

**实测签名可编可跑（`dav-c220-vec`）`[V]`**：
```cpp
FixpipeParamsV220 fp;  fp.nSize=64; fp.mSize=64; fp.srcStride=64; fp.dstStride=64;
fp.quantPre = QuantMode_t::QF322B8_PRE;  fp.deqScalar = <(uint32)float 的位型>;
Fixpipe<int8_t, float, CFG_ROW_MAJOR>(gmInt8, l0c, fp);   // rc=0
```

## §2 🔴 「编得过」在这条 API 上**不是证据**（本项目第二次踩同一个坑）

`grep` 全 SDK **没有** `CheckFixpipeL0C2GMParam` 这类 dtype 检查 ⇒ 下面的臂**全部编译通过**，包括本该非法的：

| 臂 | 内容 | 编译 |
|---|---|---|
| `q00` | `Fixpipe<float,float>` GM（正对照，rig 平时跑的） | OK 34288 |
| `q01` | `int8_t` 出参 + `QF322B8_PRE` + `deqScalar` | OK 34280 |
| **`q02`** | **`int8_t` 出参 + `NoQuant`**（模式与 dtype 不配对） | **OK 34296** |
| `q03` | `int8_t` + `REQ8` | OK 34288 |
| `q04` | `half` + `F322F16` | OK 34288 |
| `q06` | `int8_t` + `VQF322B8_PRE`（向量量化） | OK 34288 |

⇒ **编译矩阵对 `quantPre` 与 dst dtype 完全不做校验，`NoQuant` + int8 也照过。**
与下节 UB 的坑同型：「能编」和「硬件真做」是两件事。**任何 int8 判决必须真机读回字节。**

## §3 对照：`L0C→UB` 是真 no-op（结论保留，形态已钉死）

- `dav_c220/kernel_operator_fixpipe_v2_impl.h:186-196` `FixpipeL0C2UBImpl(__ubuf__*)` body = 字面
  `(void)dst; (void)src; (void)intriParams;` + 仅 `ASCENDC_DEBUG` 下 `ReportNotSupport` ⇒ **release 静默空转**。
- `kernel_struct_fixpipe.h:47` `bool isToUB;` 被 `#if (__NPU_ARCH__ == 3510)` 包着 ⇒ c220 根本没有这个字段；
  `FixpipeConfig(CO2Layout, bool isToUB)`（`:57/:64`）**静默吞掉第二个实参**。
- `copy_matrix_cc_to_ub` 只在 `dav_3510 / dav_m300 / dav_m310` 有定义，c220 只有 `..._to_cbuf` 与 `..._to_gm`。
- c220 `kernel_operator_fixpipe_impl.h` 全文 477 行：有 `FixpipeL0C2L1Impl`(`:210,:218`)、`FixpipeL0C2GMImpl`(`:256`)、
  `FixpipeL0cToL1`(`:322`)、`FixpipeL0cToOut`(`:365`)，**无 L0C2UB**。

机理：c220 的 AIC **没有 UB 端口**（UB 是 AIV 私有的），AIC↔AIV 只共享 GM/L2；L0C→L1 也救不了 AIV（AIC 的 L1 对 AIV 不可见）。
这就是 3510 才加 `isToUB` 的原因。⇒ **cube 出参必须过 GM。`[V]` 头文件。**

## §4 每 pair 字节 → c4 预测

已知（lead 实测）：HBM 稳态 **650 GB/s**；c4 = **1.495e8 pair**；现 **1560 µs**；榜首 **103.879 µs**；现值 48 B/pair。
往返字节 = `pair × 2 × B/pair`，`µs = 字节 / 650e9 × 1e6`：

| 出参 | B/pair（写+读） | 字节 | **HBM µs** | 对 1560 | 判 |
|---|---|---|---|---|---|
| f32 | 8 | 1.196 GB | **1840** | 0.85× | **判死（比现状还慢）** |
| f16 | 4（2+2） | 598 MB | **920** | 1.7× | 不够 |
| f16 宽松版 | 5 | 747 MB | **1150** | 1.36× | 不够 |
| **int8 三态** | **2**（1+1） | **299 MB** | **460** | **3.4×** | **唯一活口** |

**两个预测（均 `[U]`）**：
- **P1 = 460–560 µs ⇒ 2.8–3.4×。** 依据：纯 HBM 下限 460 µs + AIV 回读/`CompareScalar`/`GatherMask` 压实。
  **反证条件**：三态里 `code == 0` 的边缘占比若 > ~10%，重算精确链的代价吃掉这 3.4×（见 §6.4：仿真给 0.2–2.3%）。
- **P2 = 若非 2 的幂乘子被截断导致误判率上升**（10 位尾数 ⇒ 相对误差 ≤ 2^-11），`err` 上界须按截断后重算，
  否则 `code == 0` 区变宽、重算量上升。**反证条件**：真机读回字节与 numpy `RNE(saturate(x·2^n))` 参考若不一致，
  P1/P2 全部作废（且必须重新标定舍入模式）。

## §5 判决（§1–§5 范围）

**`int8 三态出参：字段/模式/乘子位宽 `[V]` 头文件钉死；三态是这条 cube 线唯一活口（HBM ≈460 µs，3.4×），但仍离榜首 104 µs 差 4.4×。`**

> 未做的（别当已知量）：`src×2^n` 是乘还是除、舍入是不是 RNE、饱和边界，**头文件一字未写** ⇒ 必须真机读回逐字节对参考。
> `-S` 取汇编被工具链拒（`unsupported option '-S' on device side`），要读指令得用 `llvm-objdump -d`。

---

## §6 int8 臂（真机，本机 `FixpipeQ8`，`dav_c220`）—— 能跑、不是 no-op，但编码**未裁决**

rig：`build/devlab/c2ub/**`；远端 `builds/c2ub`（op `FixpipeQ8`，`BUILD_RC=0` / `INSTALL_RC=0` / `error:` 0 条）、
`harness/c2ub/driver.cpp`。`uptime` load 10.2–11.4（256 核，别人的容器），**bisheng 进程 0 个，与 lead 无并发**。

值工程（决定这套臂能不能判读）：`B[k][j] = (k == j%16)` 是 0/1 选择子 ⇒ `C[i][j] = A[i][j%16]` **精确、零 fp32 累加舍入**
⇒ 主机知道 L0C 里逐字节该是什么。A 的 1024 槽装四类哨兵：并列点 `(k+0.5)/2^n`、饱和探针 ±127.4…±1e6、零带 16 点、域内均匀。
一个 op、7 个 cell（`SEM10/14/18` 只做收尾成对导出；`E` 窗内 1 次 Mmad；`M` 64 次 Mmad；`MF` 64×(Mmad+f32 导出)；`MQ` 64×(Mmad+int8 导出)），
每次启动都追加**同一对**收尾导出（f32 与 int8 同源 L0C），所以语义与带宽出自同一份二进制。

### §6.1 ✅ 已裁决：int8 Fixpipe **真的执行**，不是 UB 那种 no-op `[V]`
- `Fixpipe<int8_t, float, CFG_ROW_MAJOR>` + `quantPre = QF322B8_PRE` + `deqScalar` ⇒ 编译进二进制并**跑完 rc=0**。
- 写出的是**有结构的非平凡数据**：`distinct_codes = 130`、`nonzero = 1980/4096`、出现 `122 / 99 / 92 / 63 / 60 / 11` 等值。
- ⇒ **按预登记口径（"写出全 0 / 全 127 ⇒ 判死"），本臂不成立 ⇒ 不判死。**
- 顺带证伪了自己的第一条 no-op 假象：首跑 `q0=0 q1=-1 qL=0` 是我自己的 bug（`R=0` ⇒ 那段**根本没做 Mmad**，L0C 未初始化），
  加了"末尾必做一次 Mmad"后即恢复正常。**"读回是垃圾"先怀疑自己的臂，别先怀疑硬件。**
- 第二个 bug 也是我的：mode-0 的收尾 Fixpipe 缺 `M→FIX` 边，真机直接 `507015 L0C read/write conflict (fixp vs cube)`。
  两处都已修，修后 rc=0。

### §6.2 ✅ 已裁决：导出开销**不随 dtype 变窄而下降**，是**按次**计费 `[V]`（两跑一致）
| 臂（每核 64 次 Fixpipe） | 第 1 跑 ticks | 第 2 跑 ticks | 字节 |
|---|---|---|---|
| f32 导出（1 048 576 B） | 1039 | 980 | 4 B/元素 |
| **int8 导出（262 144 B）** | **1019** | **806** | **1 B/元素** |
| **int8 / f32 开销比** | **0.98** | **0.82** | 字节比 0.25 |

⇒ **字节掉到 1/4，时间只掉 2–18%；每次调用 ≈ 15–16 tick，两种 dtype 相同。**
与 `FIXPIPE.md` 的"固定 10–13 tick/次"一致，**证实 lead 的猜测（"可能不变，因为瓶颈是固定 tick/次"）**。
**对 c4 的含义（好消息）**：cube 侧导出 ≈ `36499 次 / 20 核 × 16 tick × 11 cyc / 1.9 GHz ≈ 169 µs`，
**低于 HBM 的 460 µs** ⇒ int8 导出没变快**不影响**三态方案的 3.4×，瓶颈仍在 HBM 往返。
**反证条件**：若 tick↔cycle 实为 24 而非 11，导出侧升到 ≈369 µs，开始与 HBM 同量级。
Mmad（64×64×16）本机 **1.6–2.4 tick/次**（`M-E` / 63，两跑差 50%，tick 分辨率太粗，别当精确值）。

### §6.3 ❌ **未裁决**：编码规则（RNE？饱和？`deqScalar` 到底生效吗）—— 且有一条**红色负信号**
我的导出布局模型错了，所以配对比较全部无效：
- `f32bitexact = 1024/4096`，且**恰好等于 `j < 16` 那个子块**（64×16 = 1024）⇒
  只有 B 的前 16 列进了 L0C，或 `dstStride` 的**单位不是元素而是 32 B**
  （`..._fixpipe_impl.h:158` 原话：`dstStride … the destination stride between the start addresses of different bursts in unit of 32B`）。
- 因此位置配对与直方图配对都**不成立**，只有提示性：三种 n 下 `HIST(dist)` 都是
  `RNE=4128 < HA=4688 < TRUNC=4784 < FLOOR=4864` ⇒ **RNE 是最接近的候选**，但 4128/8192 远不是证据。
- 🔴 **红色负信号（这条必须钉死）**：`n = 10 / 14 / 18` 三档的 int8 输出**逐字节相同**
  （`distinct_codes` 与 `HIST(dist)` 三档全等），而同一批的 **f32 输入确实随 n 变了**
  （`wit = -12451 / -778 / -48`，正好是 `A[0][0] × 1e5`）。
  **若为真 ⇒ `deqScalar` 没有生效 ⇒ 二进乘子不可用 ⇒ 三态方案判死。**
  但在布局模型已证错的现状下，这更可能仍是读数位置问题（`dstStride` 散射把真输出挪到我读的窗口之外）。
  **两者只能靠同一个动作分开：`dstStride = 0`（连续）或改走 NZ2ND 重测一次。**

### §6.4 c4 的 `code == 0` 带宽（**CPU 仿真**，`build/devlab/c2ub/_band.py`，`[U]`）
带宽由**动态范围**而非 fp32 精度决定：`n = floor(log2(127 / max|d²−r²|))`，带半宽 `0.5·2^-n`。
r = 0.0758、35000 点单位立方体、200 查询、窗口 = K=64 最近邻：

| 窗口 `max_d/r` | 取的 n | 带宽 `abs(d−r)` | **`code==0` 占比** |
|---|---|---|---|
| 1.0（恰 K 近邻） | 13–14 | 1.9e-7 … 1.9e-4 | **2.34%**（p90 3.1%，max 6.25%） |
| 1.5 | 14 | 2.0e-4 | 0.47% |
| 2.0 | 12 | 8.1e-4 | 0.80% |
| 3.0 | 11 | 1.6e-3 | 0.47% |
| 5.0 / 10.0 | 9 / 7 | 6.4e-3 / 2.6e-2 | 0.41% / 0.20% |

⇒ **仿真口径 0.2–2.3%，对 10% 判死线有 4–50× 余量** ⇒ 重算那部分吃不掉 3.4×。
**反证条件**：真窗口若含大量远超 r 的点（`max_d/r > 10`），n 掉到 6–7，带宽升到 ~0.2%，仍安全；
**真正的风险不在带宽，而在 §6.3 那条 `deqScalar` 是否生效。**

### §6.5 §6 判决
**`int8 Fixpipe 在 910B3 上真的执行（非 no-op）` `[V]`；`导出开销按次计费，1 B/pair 只省 2–18% 的 cube 侧时间` `[V]`；
`编码规则（RNE / 饱和 / 乘子生效）未裁决` `[U]`，且存在"三档 n 输出逐字节相同"的红色负信号 —— 下一步只需 `dstStride = 0` 重测一次即可分开。**

### §6.6 runbook（1-2-3-4，可重跑）
1. 编译 + 安装：`bash /workspace/dsh/scripts/c2ub_gen.sh; bash /workspace/dsh/scripts/c2ub_build.sh`（各约 2 / 4 min，看 `builds/c2ub/build.done`）。
2. 跑：`bash /workspace/dsh/scripts/c2ub_run.sh 3 10`（rounds reps），出 `harness/c2ub/run.log`，等 `run.done`。
3. 判读：看 `SEM n=..` 四行（`f32bitexact` / `HIST(dist)` / 零带 16 码）与末尾 `int8/f32 cost ratio`。
4. 每次改完只重跑 `_run.sh`（**不用重编 op**），除非动了 `q8_k.cpp` / `q8_tiling.h` / `q8.json`。
陷阱：`_devlab.py run` 里**不要**出现 `2>&1`、`|`、`||`（CloudWAF 418）；一律写 `.sh` 再 `_ship.py` 送过去。
