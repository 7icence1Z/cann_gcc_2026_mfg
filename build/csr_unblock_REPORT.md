# CSR（`RadiusGlobalCSR`）`507035` 解锁 + c6 缓存假说 —— 实测报告（v2，含 UB 字节表与 910B2/910B4 分离）

## 0. 摘要

1. **Task 1 未修好**（两轮时间盒均超，主动停）。但范围已压到**一条 `VGATHER` 附近**，并逐个**否掉**：
   长度/重复数（H1）、pad 偏移值（G2）、**UB 布局越界（§2.5 字节表）**、512-lane 拆分（H4）。只剩「偏移表内容」与「指令路径」两条。
2. **Task 2 假说被否**：`pCN` 后加 `DataCacheCleanAndInvalid` 后，c6 `mismatches` **逐字不变 = 43188/49152**。
3. **新硬读数（§2.8）**：判题机台账里 `v2325` 的 c4 = **415 µs（是时间，不是 RE）**，而 c4 是确定走 CSR 的 fp32 大格
   ⇒ **同一份 CSR 代码在 910B4（判题机）上跑完没崩，在 910B2（测量机）上 bn=40 必崩** ⇒ `507035` 是**测量机侧**现象。
4. Task 3（msprof）未做，按门槛（1、2 都完成才做）跳过。

## 1. 环境与口径（**必须先读**）

- 测量机 **HiDevLab = `910B2`（48 AIV）**（`npu-smi info` 实测），判题机 **`910B4`（40 AIV）**——**不是同一张卡**。
  所有读数 = 910B2 + CANN 9.2.1 + `driver3`，无任何平台提交。⇒ **`507035` 只在 910B2 上复现，未在 910B4 上验证。**
- 走的是**判题机路径**：`driver3` 用 `v2325_b4` 那份 host，把 `num_cores_aiv` **显式写成 40**（覆盖 910B2 的 `GetCoreNumAiv=48`），
  判据见 §2.8（故障 PC 反汇编落在 `RadiusCsrPrefixVec` 内，而该函数只在 `RadiusGlobalCSR` 里、必须过 `a.bn==40`）。
- 血统基准 `ops/radius/v2325-us4-slim`（`op_kernel/radius.cpp` 258 254 B，md5 `df7db4aa221cce2b6fb341d1ba30f3dd`），一字未改。
- 形状真值（`shapetruth`）：**`m(c4)=22272`**、**`m(c6)=43264`**；`k(c4)=64`，**`k(c6)=16`（默认）**，`k=31` 仅作对照。

## 2. Task 1：`507035` 现状

### 2.1 已确定的事实

| # | 事实 | 证据 |
|---|---|---|
| F1 | 与 `m` **完全无关** | 同 shape 只改 `m`=1024/512/2560/4096/640 ⇒ 五发全崩，PC 逐字相同 `0x…81d28` |
| F2 | 与 dtype / DD 关系不大 | `c6_j`（`24576 31 6144 2 0.25 fp32`）与 `c5_j`（`5120 64 61440 3 0.52 fp16`）同崩 |
| F3 | 真实故障点 = `RadiusCsrPrefixVec` 里 s=1 的 `VGATHER.b32`；`current` 报的是它**后面几条**（§2.6） | 反汇编 |
| F4 | 错误码恒定 | `error code = 0x4000000000000000`、`vec error info: 0x70000002e`、`mte 0x1c0600000a` |
| F5 | 静态上界全在界内；**UB 布局也不越界**（最高活字节 190976） | §2.5 |
| F6 | **与 gather 长度无关**：`n8`=1024（16 repeats）与 512（8 repeats）同崩；拆成两段 512-lane 也同崩 | §2.7 |

### 2.2 逐字日志（真机 stdout，未改写）

`dbgB/s1..s5`（只改 `m`）同构，取 `m=512`：

```
RUN rc=507035 verify=SKIP mismatches=-1/0
MSG: EZ9999: Internal error!
EZ9999[PID: 36474] … An error occurs on the device(chipId:3, dieId:0), … the error is fftsplus aivector error, core id is 0,
error code = 0x4000000000000000, dump info: pc start: 0x12c041272f98, current: 0x12c041281d28,
vec error info: 0x70000002e, mte error info: 0x1c0600000a, ifu error info: 0x3f0cdcc004180
```

### 2.3 bracketing：故障在「iA 倍长之后、第一个 Cast 之前」

| 安装 | 唯一改动 | 结果 | `current` |
|---|---|---|---|
| `v2325_b4` | 基线 | 崩 | `0x…81d28` |
| `dbgP1` | `Adds(A,src,0,n8)` 后 `return` | **不崩**（`s2 rc=0 verify=FAIL mismatches=65505/65536`） | — |
| `dbgP2` | s=1..4 循环前（含 iA 倍长）`return` | **不崩**（同上） | — |
| `dbgP3/P4/P5` | 三个 Cast 尾巴前/中/后 `return` | **全崩** | `81dfc`/`81e08`/`81da0` |
| `dbgG1` | `Gather`→`Adds(B,A,0,n8)` | 崩但换址（下游 garbage） | `0x…85624` |
| `dbgG2` | pad 偏移 `c8*4`→`0` | 崩同址 ⇒ **pad 值不是触发条件** | `0x…81d14` |
| `dbgH1` | `C = min(C,512)` | 崩 ⇒ **长度不是触发条件** | `0x…81d90` |
| `dbgH4` | 512-lane 分片 gather（语义等价） | 崩 ⇒ **拆分不是修法** | `0x…81f64` |

### 2.4 两条被推翻的旧归因

1. **前驱的 `0x8167c` 是伪迹**：那是 `dbgA`（禁用 Gather 循环）产生的新故障点；基线是 `0x…81d28`（偏移 `0xED90`，`_512` 基址 `0x72f98`）。
2. **「G1 去掉 Gather 还崩 ⇒ 不是 Gather」读法错**：G1 的 `B=A` 让前缀值逐轮翻倍，报错点是下游 garbage，不构成反证。

### 2.5 UB 布局字节表（**交付物本体**；「`oSB` 越界」嫌疑 → **算术否掉**）

物理 UB 上界真值取 CANN 自己的头文件（真机 `grep`）：

```
include/pto/npu/a2a3/TMrgSort.hpp:20:  constexpr const int UB_SIZE = 196608; // 192*1024 B
include/pto/npu/a2a3/TTrans.hpp:917/945/990:  同上
```

**关键**：`oSA`/`oSB` 在 **DD=2 下是死常量**——DD=2 的 `spA`/`spB` 张量用的是覆写常量
`spAOff = 180736` / `spBOff = 30720`（L3280/3281），构造在 `LocalTensor<float> spB{TPosition::VECCALC, spBOff, spcap}`（L3313）。
`oSB = 197120` **从未被任何 `LocalTensor` 基址采用**，越界只存在于纸面。
L3329 的 `static_assert` 注释还逐字写着「`v2045 DD==2 spB aliases dead cAcc/qAcc`」⇒ 这些别名是**设计内的**，不是事故。

DD=2 实际构造的每个区间（字节；全为 32 B 整数倍）：

| 张量 | `[起, 止)` | 长度 | 备注 |
|---|---|---|---|
| `cOff`…`hrow`（9 张 `ccap` 表） | `[0, 46080)` | 9×5120 | 已含 `sramp` `[5120,10240)`、`off8` `[20480,25600)`、`spB` `[30720,38912)` 三个**别名**区 |
| `ppx`（`A`） | `[46080, 62464)` | 16384 | 同时被 `hblk` 别名到 `[46080,78848)` |
| `ppy`（`B`） / `ppz`（`E`） | `[62464, 95232)` | 2×16384 | `ppz` 又被 `cidA..E` 别名到 `[78848,89088)` |
| `ppj`（`iA`） | `[95232, 111616)` | 16384 | |
| `dd` / `tmp`（`iP`） | `[111616, 144384)` | 2×16384 | **故障现场三块之二** |
| `msk`+`hits` | `[144384, 161280)` | 16896 | |
| `qcb`/`qif`/`raw`/`halves`/`row32` | `[161280, 180736)` | 19456 | |
| `spA`（有效） | `[180736, 188928)` | 8192 | 顶掉死常量 `oSR`/`oOF` |
| `rmp` | `[188928, 190976)` | 2048 | **全 kernel 最高字节 = 190976** |

- **190976 ≤ 192512（工程自设线）≤ 196608（`UB_SIZE`）** ⇒ **没有任何活区间越界，余量 ≥1536 B**。
- DD=3 同法：最高 `ubEnd = 191520`（余 5088 B）；DD=3 的 `oSB=167456` 是活的，`+13824 = 181280` 也在界内。
- ⇒ **③ 号嫌疑（UB 基址落在物理 UB 之外）证伪**；`0x4000000000000000` 不能再用「基址越界」解释。

### 2.6 `current` 那条 PC 不是肇事指令（反汇编）

`build/csr_dbg/dbg_f32.txt`（`_512` 符号）逐字：

```
   81d10:  8002024a  VGATHER.b32  [X1], [[X0]], X4, MASK     ← 肇事（s=1 尾块 gather）
   81d14:  0a009000  CMP.EQ.s64   X9, #0
   81d18:  40e01800  BAR.ALL      <…_256_mix_aiv+0x6>
   81d1c:  03c1e980  LD.b64       X0, [X30], #-1664, #0
   81d20:  07020000  MOV          X1, #0
   81d24:  80400084  MOVEMASK     MASK[1], X1
   81d28:  07080008  MOV          X4, #8                 ← 基线报的 `current`
```

`0x81d28` 是 `MOV X4,#8`（s=8 循环常量预置），**纯寄存器指令不可能越界** ⇒ `current` 只是「上报时核已走到哪」。
这解释了所有变体 `current` 都在 `0x81d14`–`0x81f64` 之间小幅漂移：**漂的是报告点，不是肇事点**。

### 2.7 H1 / H4 实测（逐字）

```
H1 s2 : RUN rc=507035 verify=SKIP mismatches=-1/0   H1 s2 pc: current: 0x12c041281d90
H1 c6j: RUN rc=507035 verify=SKIP mismatches=-1/0   H1 c6j pc: current: 0x12c041e81cb0
H4 s2 : RUN rc=507035 verify=SKIP mismatches=-1/0   H4 s2 pc: current: 0x12c041281f64
H4 c6j: RUN rc=507035 verify=SKIP mismatches=-1/0   H4 c6j pc: current: 0x12c041e81f64
```

⇒ 「把 `n8` 上限从 1024 降到 512」这条候选修法**已直接否掉**；拆成两段 512-lane（逐元素语义完全等价）也不是修法。

### 2.8 路径确认（`csrok`）+ 910B2/910B4 不对称

准入是源码逐字可查的（L3754–L3769）：

```cpp
3754:  if (a.seg || a.bn != 40) { return false; }        // bn 必须恰为 40
3757:  const bool kW = ((a.k & 7) != 0);                 // k 不是 8 的倍数
3765:  if (kW) { if (!((DD==2) && !FP16 && a.k>=9 && a.k<=31 && a.n>=4096 && a.n<=8192)) { return false; } }
3767:  else if (((((DD==2) && FP16) ? (a.k < 16) : (a.k < 32))) || a.k > 2048) { return false; }
```

- **`k=16` ⇒ `kW=false` ⇒ L3767 的 `k<32` 命中 ⇒ 整臂拒绝 ⇒ `csrok=0`**（与 `v2330-q1probe` 的 bn=40 实测一致）
  ⇒ **若 `k(c6)=16`，c6 一次都不走 CSR**，c6 的 `43188` 与 CSR、与本报告的崩溃都无关。
- **`k=31` ⇒ `kW=true` ⇒ L3765 的窗口 `D=2 ∧ !fp16 ∧ k∈[9,31] ∧ n∈[4096,8192]` 恰好放行**（该窗口就是为 c6 形状类写的）。
- `k(c6)` 旁证（16 B/命中反算）：`k=16` ⇒ `11.08 MB / 31.061 µs = 357 GB/s`（89% 峰值，合理）；`k=31` ⇒ `691 GB/s`（173%，不可能）
  ⇒ **`k(c6)=16` 为默认**；走 CSR 的是 c4（`k=64`⇒`kW=false`、`64≥32`⇒放行）与 c5（`DD=3 fp16 k=64`⇒放行）。
- **我的崩溃读数确实在 CSR 臂内**：故障 PC 反汇编即 `RadiusCsrPrefixVec` 的 `VGATHER`（§2.6），该函数只被 `RadiusGlobalCSR` 调用
  ⇒ 已过 L3754 ⇒ **40 块钳制在 910B2 上真生效**，测的是判题机那条路径。
- **但它不等于「判题机上会发生」**：判题机台账里 `v2325` 的 **c4 = 415 µs（时间，不是 RE/WA）**，c4 正是确定走 CSR 的 fp32 大格
  ⇒ **同一份 CSR 代码在 910B4 上跑完没崩、只是慢；在 910B2 上 bn=40 必崩**
  ⇒ **`507035` 判为 910B2 侧现象**（48 AIV / 该卡 CANN 的 `VGATHER` 路径），判题机损失是 **c4 太慢（415 µs vs tbest 80.1）**，不是崩溃。
  ⚠️ 这是**推断**（我无判题机权限，415 µs 引自 `build/csr_arch_audit_2325/REPORT.md` §1）；反证见 §6。

### 2.9 还没拿到的证据（下一位从这里接）

| 序 | 实验 | 判据 | 成本 |
|---|---|---|---|
| E1 | `Gather` 前把 `iP[0..7]`、`max(iP)` 塞进 `a.o0`（`driver3` 打印 `MM i=… got=…`），先做 `dbgG1` 那种**无 Gather**版本让核活到比较阶段 | `iP[0]>0` 或 `max>4096` ⇒ **偏移表垃圾**（`iA` 播种 / `Adds<int32>` 负标量） | 1 build + 1 run |
| E2 | `Adds(iP,iA,-4*s,n8)` → `Duplicate(iP,0,n8)`，保留 Gather | 不崩 ⇒ 同 E1；仍崩 ⇒ **指令/描述符侧** | 1 build + 2 run |
| E3 | `Gatherb`（字节粒度，免 32 B 对齐）替 4 次 `Gather` | 通过 ⇒ 正式修法 | 1 build + 9 run |

## 3. Task 2：`syncAll` 跨核缓存假说 —— **被否**

`ops/radius/v2331-csr-dcci/`（新目录，血统 `v2325-us4-slim`，本包 md5 `1793d5790f35049bb61fc4ea95a45936`，+96 B），
唯一变量 = L4881 前插一行（API 形态抄本仓真机先例 `refs/others/code/op_kernel/pinv_cube_residual.h` L19/67/78/169）：

```cpp
    DataCacheCleanAndInvalid<float, CacheLine::SINGLE_CACHE_LINE, DcciDst::CACHELINE_OUT>(gCN);
    syncAll();
    DataCopyPad(u.dd, gCN[(uint32_t)q0], {1u, (uint32_t)(nq * 4), 0u, 0u, 0u}, padF);
```

同会话 A/B（`.o` md5 `0829dd76…` ≠ 基线 `f3c813e6…`，确认 DCCI 真编进）：

```
# 基线 v2325_b4
CELL c6 :: RUN rc=0 verify=FAIL mismatches=43188/49152 :: kernel_us median=72.380 min=71.600 mean=74.768 max=84.340
# 加 DCCI  v2331d
CELL c6 :: RUN rc=0 verify=FAIL mismatches=43188/49152 :: kernel_us median=72.540 min=71.120 mean=74.380 max=83.580
```

⇒ `43188/49152` **逐字相同**，8 格逐格相同（`c2` 同为 `5325/10240`）⇒ **c6 的 FAIL 不是 `pCN` 跨核可见性**，假说证伪。
（`v2136` 的 c6 `0/49152` 与 `v2325` 之差仍未解释；若 `k(c6)=16`，最可能的解释是**两条都不走 CSR**，差异来自别处。）

## 4. Task 3：msprof 三项标定 —— 未做

门槛是「1、2 都完成才做」；1 未完成，且 `msprof op_summary` 需真机独占，与 Task 1 反复 build/run 抢同一台机。

## 5. 前驱 `dbgP3/P4/P5` 各改了什么

三者都是 `src_v2325_b4` 整目录拷贝 + `sed` 插一行 `if (C > 0) { return; }`（`C` 恒 >0 ⇒ 无条件早退）：
`P3` 在 `Cast(offT,E,…)` **前**、`P4` 在同一 Cast **后**（多吃 `Add(E,E,pre,n8)`）、`P5` 在末尾 `offT.SetValue(…)` **前**。
前驱**建好但从未跑**；本轮补齐，**三个全 `rc=507035`，`c6_j` 也全崩** ⇒ 砍尾巴救不了，故障确实在循环区。

## 6. 最可能被推翻的结论 + 反证条件

**结论 C（主判断）：故障是 `RadiusCsrPrefixVec` 里 `VGATHER.b32` 的那条指令路径在 910B2 + bn=40 下的行为，
与偏移表长度、pad 值、UB 布局都无关；且它在 910B4（判题机）上不复现。**

- 反证 1（最可能先兑现）：E1 读回 `iP` ⇒ 若 `iP[0] > 0` 或 `max(iP) > 4096`，则 C 错，真因是**偏移表垃圾**。
- 反证 2：E2（`Duplicate(iP,0,n8)` + 保留 Gather）不再崩 ⇒ C 错（同上）。
- 反证 3：若在 910B4 上重跑 `c4_j`（`m=22272`、`k=64`）也崩 ⇒ 「910B2 侧现象」错，`507035` 是判题机真问题。
- 反证 4：若 `k(c6)=31`（即 16 B/命中反算不成立）⇒ c6 走 L3765 窗口走 CSR ⇒ c6 的 `43188` 要重新记到 CSR 账上。

## 7. 交付 / 未完成

- 新包：`ops/radius/v2331-csr-dcci/`（+96 B，`NOTES.md` 记血统 md5、单变量行号、预登记判据、`sid = 未发`，并附实测负结果）
- 新脚本：`build/csr_dbg/{dbg_bracket.sh, dbg_gfix.sh+patch_gfix.py, dbg_dcci.sh+patch_dcci.py, dbg_h3.sh+patch_h.py}`
- 远端产物全在新目录：`/workspace/run_9502/{src_dbgG1,src_dbgG2,src_dbgH1,src_dbgH4,src_v2331d}` + `inst/{dbgG1,dbgG2,dbgH1,dbgH4,v2331d}`（未覆盖任何 `inst/v2325*`）
- **未完成**：① `507035` 未修好，任务书要求的「3 fixture × 3 radius 全 `verify=PASS`」**一条 RUN 都没拿到**（不伪造）；
  ② c6 的 `43188` 真因未定位（只否掉缓存假说）；③ Task 3 全未做；④ `E1/E2/E3` 未做。
