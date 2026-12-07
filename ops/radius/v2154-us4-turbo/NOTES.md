# v2154-us4-turbo —— 小 case 薄路径「四刀」（只动 `RadiusSmallDirect`）

> **状态：只做过本地语义对拍（`_suite_vec` / 自建驱动），从未上过判题机 ⇒ 一切时间/收益都是 `[UNVERIFIED]`。**
> 本包**未发炮**，`sid` = 未发。

## 1 血统 / 唯一变量

| 项 | 值 |
|---|---|
| 父包 | `ops/radius/v2136-c2-thin-unlock`，`op_kernel/radius.cpp` = **314 012 B**，md5 **F1C4236DCE5F6642A1446DEDFF3938A3** |
| 本包 | `op_kernel/radius.cpp` = **318 044 B**（+4 032 B），md5 **A120736286E2FBB3F172C8E6DC2EB57F** |
| 其余三个提交文件 | 与父包**逐字节相同**：host `radius.cpp` 22 801 B `3A9117F4CBEC71B55C9DC38203ABCD38` / `radius_tiling.h` 1 562 B `1036A15004028CF2B3069319C56A7618` / `tiling_key_radius.h` 3 430 B `AFADA4AE46BF3485043760DD0BD40BDE` |
| 4 文件合计 | **345 837 B** < 390 000 ✅；`CRLF = 0` ✅；`GetWorkspaceSizes(1)[0] = 0` 未动 ✅；5 个 `noinline` 未动 ✅ |
| 唯一变量 | **只在 `RadiusSmallDirect`（现 L2306–L2941）内部**的四刀；`c3/c4/c5/c6` 一行未碰（它们的入口 `RadiusRunRange` / `RadiusGridScan` / `RadiusQueryCells` 全未改） |

## 2 四刀（逐条给行号）

### 刀 1 —— 发布 / 收尾链整段走 **int32**（最大的一刀）

| 位置 | v2136 | v2154 |
|---|---|---|
| L2481 / L2505 | `ixf`（float 恒等表）+ `Adds(ixf,…,(float)(int32_t)sp)` | `ixi32`（int32 恒等表）+ `Adds(ixi32,…,(int32_t)sp)` —— **同缓冲、同字节数、同循环** |
| L2700 / L2704 | `Duplicate(tmpf/cS, -1.0f, kk8i)` | `Duplicate(tmpi/o1i, (int32_t)-1, kk8i)` |
| L2717 | `GatherMask(tmpf,…)` + `Adds(cS,…)`（float 拷贝） | `GatherMask(tmpi,…,ixi32,…)` + `Adds(o1i[rowOff], tmpi, (int32_t)0, kk8i)` ⇒ **命中 = j、空槽 = `0xFFFFFFFF`；0 次 `Cast`** |
| L2828–L2840 | `Cast(o1i,cS)` + `Mins(ft,cS,0)` + `Adds(+1)` + `Mul(ft,ft,qv)` + `Adds(-1)` + `Cast(o0i,ft)`（6 op + 5 `PIPE_V`） | `Mins(fti, o1i, (int32_t)0, tot8i)` + `Or<uint16_t>(o0i, fti, qvi, 2*tot8i)`（**2 op + 1 `PIPE_V`**） |
| L2330 | 入口闸 `a.m >= 16777215` | 追加 `\|\| a.m > 65535` —— `Or<uint16_t>` 要求 `qi` 高 16 位为 0（`0xFFFFFFFF \| qi` 严格等于 `-1`） |

`o0i` 的语义：命中 `0 | qi = qi`，空槽 `0xFFFFFFFF | qi = -1`。**结构上不可能出现 v2136 c2 那种「空槽 = 0」**。
`segA` 支的三区序**一个字节没动**（只把标量发布的目标从 `cS` 换成 `o1i` 的 int32 行）。

### 刀 2 —— `segA` 支把「每查询一次 V→S」压成「每批一次」

* L2742–L2754：原 `for t { GatherMask; selCnt[t] = selv; PipeBarrier<PIPE_V>(); }`（每查询 1 次 **V→S 硬等** + 1 道屏障）
  ⇒ 现在是「先发完 `rem` 条 `GatherMask`（落点 `d2[t*asw]` 互不相交、同 pipe 保序）→ 一道 `V_S` → 统一回填 `selCnt`」，
  **V→S 从 `rem` 次降到 1 次**（c2/c8 的 `rem = 4`）。
  判据基础：掩码字序已被 `v653-bitscan` 证实 LSB-first；`selv` 与写回值之间只靠这一道同步。
* L2755–L2770：`px`/`py` 是 **GM 标量读**（≈73 cycle/次）。同一 y 批内连续查询的 `xb/xbe` 逐字相同
  ⇒ 只在 y 批号 `scB` 变化时读一次，**每查询 2 次 GM 读 → ≈0 次**（`scB` 的推进式、clamp 式与 v2136 逐字等价）。
* L2751–L2752：`d2` 在 `segA` 支一律按 `ReinterpretCast<int32_t>()` 读（见 §5 的「修掉的真 bug」）。

### 刀 3 —— 两段纯初始化提到 `MTE2_V` 之前（与在飞的 x/y DMA 重叠）

L2509–L2526：

* `qvi`（每查询一个 `qi`，`nq` 条 `Duplicate`）原来在「整批收紧之后」的关键路径上 ⇒ 现在与 x/y DMA 重叠。
* `k % 8 != 0` 的写回掩码 `mkp`（原 `Duplicate + V_S + nq×SetValue + S_V` = **两次流水线排干**，且紧贴两条 `GatherMask`）
  整段提前到 `MTE2_V` 之前；条件 `(kk & 7) != 0` 与其真实使用条件**逐字等价**（`kk8 == kk` 那支在用到它之前就 `return` 了）
  ⇒ `k % 8 == 0` 的格（c1/c7/c2 的 k=32）连这段都不发。L2873 原位置只留注释 + `(void)prow/(void)lastb`。

### 刀 4 —— 尾部 WAR 屏障条件化

L2721：`!segA` 支每批末的 `PipeBarrier<PIPE_V>()`（读 `tmpi` ⇒ 下一轮 `Duplicate` 覆写它的 WAR）只在
`q0 + Tb < qseg`（即**还有下一批**）时才发。最后一批的那道纯属白花。
`PipeBarrier<PIPE_ALL>()`（函数出口那道）**保留不动**（1 cycle，改它风险/收益不成比例）。

## 3 本地证据（**只证语义，不是性能证据**）

### 3.1 常设门禁对本函数 **零覆盖**（重要，请 lead 记账）

`build/v2154_cov.py`（新建）在 TU 副本里插 4 个计数器，跑常设 `_suite_vec.py` 的 29 个用例：

```
TOTAL  gA=0  gB=0  gC=0  gD=0     # gA = 进 RadiusSmallDirect 的次数
```

`RadiusSmallDirect` 挂在**真机 `KernelRadius::Process()` 的薄路径**上（`radius.cpp` L5735 的
`okEnt && (kAli || (nq<=16 && nq*fk<=1024))` → L5756 的直调），而本地驱动只调 `RadiusRunRange`
⇒ **29/29 全绿对本次 4 刀等于零覆盖**（AGENTS §9 ⑳ 的同一个坑）。
附带事实：`_suite_vec.py` 的 B 列对**父包 v2136 也编不过**（`build/research/2dtile/shim2dt.h` 缺
`Sort32` / `MrgSortSrcList` / `MrgSort` / `HardEvent::MTE2_S`，v2032 格首排池用到）⇒ 这不是本包引入的。
本包 A 列：`编译 OK: v2154-us4-turbo_A.exe`（A 列不含 `RADIUS_HAVE_VEC`，与父包逐字节同源）。

### 3.2 自建驱动直调薄路径（`build/v2154_verify.py`，18 个形状）

在**驱动副本**里把 `RadiusRunRange(a)` 换成真机同式调用
`RadiusSmallDirect<DD,FP16>(a, a.q0, a.q1, 0, E, 0, E, true)`（`entryFull = true`，与 L5756 逐字同参），
每个形状跑三个二进制：`v2136-薄` / `v2154-薄` / `v2154-标量臂（REF，不定义 RADIUS_HAVE_VEC）`，`bn = 20`。

```
RESULT: PASS   (0 项不一致 / 共 18 个形状)
```

| 判据 | 结果 |
|---|---|
| ① `v2154-薄` ≡ `v2136-薄`（逐字节） | **18/18 True** —— 含 `segA`（bx=4/by=4 三区序）、`k%8!=0`（k=100）、`k≥64`、`k=8`、`n=2048`、DD=3、fp16 |
| ② `v2154-薄` ≡ 标量臂 REF（逐字节） | **全部 `!segA` 形状 True**（c1 / c1-dense / c1-k100 / c7-ign / c8×4 / DD=3×2 / fp16×2） |
| ③ 空槽审计 | 18/18 通过：`j == -1` 的槽位必定 `i == -1`；`j >= 0` 的槽位必定 `0 <= j < n` |
| 覆盖样例 | c2-bx4by4-k32：5120 槽 = 104 命中 + 5016 空槽；c2-dense：5120 命中 / 0 空槽 |

### 3.3 可量化的指令条数变化（shim 计数器）

| 形状 | vec 条数 v2136 → v2154 |
|---|---|
| c1-k32 / c7-ign / c8-bx1by4 / f16-d2（`nq=4`） | **830 → 770（−60）** |
| c2-bx4by4-k32 | **1260 → 1200（−60）** |
| c8-bx1by4-k32 | **1420 → 1360（−60）** |
| DD=3 同形 | 1005 → 945（−60） |

⚠️ shim 的 `UBget` 在 v2154 上被**抬高**（9750 → 14550）—— 那是本地 `Or` **逐 lane 桩**（每 lane 两次
`GetValue`）造成的假象，真机 `Or` 是一条向量指令。shim **不计** GM 标量读与屏障（drv 打印 `-1`）
⇒ 「GM 标量读 −16 次/核」「屏障 −13 道/核」只有**解析式账**，本地无读数（见 §4）。

## 4 预期增益 `[UNVERIFIED]` + 预登记判据

每核每批的解析式账（c2/c8，`bn=20`、`nq=4~8`、`Tb=4`）：

| 项 | v2136 | v2154 |
|---|---|---|
| 魔数链向量指令 | 6（+ `nq` 条 `Duplicate`） | **2** |
| 魔数链 `PIPE_V` | 5 | **1** |
| `Cast`（float→int32 收尾） | 2 | **0** |
| `segA` GatherMask 循环屏障 + V→S | `rem−1` 道 + `rem` 次 V→S | **0 道 + 1 次** |
| `mkp` 初始化排干（`k%8!=0`） | `V_S + S_V` 两次 | **0（已与 DMA 重叠）** |
| `px/py` GM 标量读 | 2~3 次/查询 | **≈0.3 次/查询** |
| 尾部 WAR 屏障 | 每批 1 道 | 末批 0 道 |

**期望**（`[UNVERIFIED]`，依据 = 910B3 的 msprof 分解：c2 `scalar .62 / vec .43 / 4.93 µs`，
c1 `scalar .53 / vec .50 / 4.25 µs`，c7 `.48/.51/4.22`，c8 `.51/.52/4.40`）：

* **c2 最受益**：`scalar` 占 62% 且它是唯一「`rem=4` 的 `segA`」格 ⇒ 期望 **−8% ~ −14 %**（4.93 → 4.3~4.5 µs）。
* c1/c7/c8：`!segA` 支，主要吃刀 1 + 刀 3 + 刀 4 ⇒ 期望 **−3% ~ −6 %**（4.2~4.4 → 4.0~4.2 µs）。

**预登记判据（910B3 msprof A/B，同一窗口、v2136 与 v2154 各一发）**：

1. **通过**：c2 的 `aiv_scalar_time` 相对下降 ≥ 15%，且 `t(c2)` ≤ 4.55 µs（−7.5%）；
   同时 c1/c7/c8 的 `t` 都不退化（噪声带 ±0.05 µs，c2 ±0.18 µs）。
2. **判负回滚**：c2 的 `scalar` 不动（< 3%）⇒ 说明 `px/py` 缓存与 V→S 合并没兑现，回滚刀 2。
3. **反证条件**：只有 c2 动、c1 反向明显（> +0.2 µs）⇒ 先怀疑窗口（c2 是同码可漂 18% 的窗口计），
   不要当成机制兑现（`AGENTS` §0.6 第 6 条）。
4. **若 `vec` 反而上升** ⇒ `Mins<int32_t>`/`Or<uint16_t>` 在硬件上没有走融合通道，按 §6 退回。

## 5 已知风险（上真机前必读）

1. **`Or<uint16_t>` 是本包唯一「本仓无判题机读数」的指令。**
   唯一依据 = 真机先例
   `build/research/eigh-distill/extract/hit_lasth0pe/eigh/op_kernel/eigh_secular_common_b.h:46`
   的 `AscendC::Or(lt_num_u16, lt_num_u16, lt_eye64_u16, tot_u16);`（上届实际提交过的算子）。
   **禁用清单没碰到它**（禁的是 `And<uint8_t>` / `And<int32_t>`）；`And<uint16_t>` 已在 T44 真机跑过，是同一族。
   ⚠️ 一旦 910B3 报「找不到 `Or`」或 Runtime Error ⇒ 走 §6（一行开关退回 float 魔数链）。
2. **`Mins<int32_t>` / `Adds<int32_t>` / `GatherMask` 目标端 int32 都是已验证形态**
   （`Adds<int32>` = `v719-tabdouble` 判题 8/8 Pass；`Mins` 与 `Adds` 同族模板）。**没有用** `Muls<int32_t>`、
   `Duplicate<int64_t>`、`Select(`、`RoundMode::CAST_FLOOR`、`(float)(<unsigned>)`。
3. **新入口闸 `a.m > 65535`**：只为让 `Or<uint16_t>` 的 `-1` 严格成立。c1–c8 的 `m` 远小于 65 535
   （c1 `m=75`、c2/c8 `m≈160` 级、c5 `m≈5.1e3`），**不改变任何现有格的路由**。
4. **`32 B` 写粒度**：本包所有 `Duplicate`/`DataCopyPad`/`Cast` 的起止都仍是 8 对齐（`kk8` 是 8 的倍数、
   `asw = as` 是 256 的倍数）⇒ 与 v2136 同一套对齐假设，没有新增非对齐写。
5. **本地修掉的一个真 bug（留档）**：`GatherMask` 是**逐位搬运**。刀 1 把源从 `ixf`（float 位型）换成
   `ixi32`（整数位型）之后，`segA` 支的二分与发布若仍按 float 读 `d2`，读到的是 `1.4e-45` 之流 ⇒
   三区序全乱（`build/v2154_verify.py` 第一版就在 `c2-bx4by4-k32` 抓到 2 格 DIFF）。
   修法 = `segA` 支所有 `d2` 标量读改走 `ReinterpretCast<int32_t>()`（整数比较，语义更硬）。
   **修完 18/18 全等。**
6. `RadiusSmallDirect` 原函数仍有一个本地 `Or` 桩，包在 `#if defined(FPGATE_LAND) || defined(SHIM_LOOSE_IDX)`
   （= 只在本地 shim 里定义的宏）⇒ **平台侧整块被预处理器丢掉，0 字节**（L2294–L2304）。

## 6 若 `Or` 在 910B3 上不成立（降级方案，不必另建包）

把 L2828–L2840 的两条指令换回 v2136 的 float 魔数链（把 `cS`/`ft`/`qv` 的 float 版本恢复），
其余**三刀（2/3/4）独立有效**，预计仍能拿 c2 的 `scalar` 收益（刀 2 是 c2 的大头）。
即：`Or` 只影响「−4 条向量指令 + −4 道屏障」，不影响本包最值钱的那部分。

## 7 复现命令

```
python -B build\v2154_cov.py        # 覆盖探针：证明常设门禁 gA=0（并生成 build/v2154_shim.h）
python -B build\v2154_verify.py     # 18 形状 × 3 二进制：B≡v2136、B≡REF、空槽审计
python -B build\_suite_vec.py v2154-us4-turbo   # A 列编译 OK；B 列与父包同因编不过（冻结 shim 缺 sort）
```
