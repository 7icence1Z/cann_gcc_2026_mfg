# v1976-c3-fastgrid —— c3 专用「4096 宽格点 + rawH 双缓冲 + 定长向量写回」臂

> **sid = 未发**（本包从未提交平台；包内不借用任何他人 sid）
> **血统**：整目录复制自 `ops/radius/v1942-cells-novs/`（4 个上传文件 + 本文件；md5 见 §2）
> **唯一变量**：`op_kernel/radius.cpp` 的 **L2218–L2521**（本地插桩全局 + 新臂体）+ **L2594–L2601**（调用点）
> **其余 3 个上传文件与父包逐字节相同** ⇒ 本包只动了**一个文件的纯增量区**，父包既有行一个字节都没改。
> **所有性能数字一律 `[UNVERIFIED]`** —— 本机无 NPU、不提交平台；本地仿真只证明**语义**。

---

## 0. 一句话

c3（`D=2 / fp16 / 单批 / K=64`，基线 `71.374 µs` @40 核）的**扫描段**里最贵的一族是「每命中 1 次
标量落槽 + 整数除法 + 逐命中取号」。本包不动闸门、不动候选顺序，只**换写回通道**：
`GatherMask` 压实后**一条定长向量写**整行铺回，配合 `NB 2048→4096` 与 `rawH` 双缓冲。
**目标 38–48 µs（单格 33.9 → 50.7~71.7 分，均分 +2.1 ~ +4.7）`[UNVERIFIED]`。**

---

## 1. 为什么打这一炮（依据是判题读数，不是我测的）

1. `build/c3_hunt/REPORT.md` 对 c3 复现形（`m=1210, K=64`）的归因：**扫描段占 91%**，其中
   「每命中 1 次标量落槽」（`/(DD*4)` 整数除法 + 2×`SetValue` + `RadiusPut2` 边界检查）
   = **42.0 µs ≈ 全格 50%**；单次 V→S ≈ 100 cycle、单次 UB `SetValue` ≈ 7.4~24.7 cycle
   （`FACTS.md` §23/§27、`OPLAW.md` §2）。
2. c3 基线在 40 核下 `71.374 µs`（v1962 NOTES；同日另一枪 `69.754`）`[REAL, 不同日]`，
   而「扫描」本身只有 ≈16.5 µs ⇒ **NB 抬到 4096 最多省一半块访问（≈4 µs），删掉逐命中族值 ≈20 µs**。
   ⇒ 主收益必须来自**写回通道**，块宽只是配套。
3. `NB 2048→4096` 是本仓唯一被**双发复现**的真机制（`v659`/`v663`：c5 −10~12%），
   但它**必须带门**：一律 4096 让 c7 +885%（UB 越 188 KB）、c1 +48.8%、c3 +8.7%。
   ⇒ 本包把 4096 关在一个 `if constexpr` 闸后面，闸不过时**一个字节都不写**。

---

## 2. 血统与字节事实

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp`（父包 v1942-cells-novs） | 164 588 | `28DB07615517C735127F1308207D28C9` |
| `op_kernel/radius.cpp`（**本包**） | 183 816 | `A5E26E43757585C30AD37AACA66163FB` |
| `op_kernel/radius_tiling.h` / `tiling_key_radius.h` / `op_host/radius.cpp` | 1 562 / 1 146 / 13 440 | `1036A15004028CF2B3069319C56A7618` / `C34C69A6DDB6E9922249C51E8A2A1E88` / `C281F275527B9B83538CD82513BFC720`（**与父包逐字节相同**） |
| `build/v1976_c3/test_v1976.py` | — | `06705B2D6AC754AE2E71012770228621` |

* 复制后**逐一核对 md5**：`op_kernel/radius.cpp` 与父包一致 ⇒ 起点干净。
* 全部 5 个文件 **CRLF = 0**（`_prefire_check` A6/C2 要求）。
* `build/_prefire_check.py --parent=ops/radius/v1942-cells-novs` 口径：**新增/改动 313 行**，
  `0 err / 12 warn`，`RESULT: PASS（可发）`；12 条 warn 全是「新增 flag 编号」提示（见 §3.2 的配对证明）。
* 源码 183 816 B ≪ 390 KB 上限；`workspace_bytes` 仍是父包的 `0`（未动 host）。

---

## 3. 设计

### 3.1 UB 布局（176.5 KB ≤ 188 KB，全部 512 B 倍数 ⇒ 32 B 对齐）

| 偏移 | 字节 | 用途 | 复用 |
|---|---|---|---|
| `oMK=0` | 512 | `mk8` 掩码（4096 bit） | — |
| `oC0=512` | 16 384 | 平面 0 float[4096] | 收尾复用为 `o0l` int64[2048] |
| `oC1=16896` | 16 384 | 平面 1 | 收尾复用为 `o1l` int64[2048] |
| `oD2=33280` | 16 384 | `d2` | — |
| `oTT=49664` | 16 384 | `tt` | 查询内复用为 `tmp` int32[4096] |
| `oIXT=66048` | 16 384 | 字节偏移表（int32 值域 `j*8`，**uint32 视图**给 `Gather`） | — |
| `oIDT=82432` | 16 384 | 恒等表 int32[4096] | — |
| `oRAW=98816` | 32 768 | `raw` float[8192]（4096 点 × D2） | **前 16 KB 复用为 `ixb` int32[4096]** |
| `oRAWH0=131584` | 16 384 | `rawH0` half[8192] | — |
| `oRAWH1=147968` | 16 384 | `rawH1` half[8192] | — |
| `oO0I=164352` | 8 192 | `o0i` int32[2048]（i 列） | — |
| `oO1I=172544` | 8 192 | `o1i` int32[2048]（j 列） | — |
| **`uEnd=180736`** | | `static_assert(uEnd <= 188*1024)` @ **L2332** | |

### 3.2 每块的生命周期与 flag 配对

```
预取块 0 → SetFlag<MTE2_V>(0)            （iframe：块 0 的 DMA 在「造表 + y 解码」里飞完）
if (nb>=2) SetFlag<V_MTE2>(1)            （rawH1 初始空闲）
造表（所有向量写都是 8 的倍数，见 §3.6）
for b in 0..nb-1:
    WaitFlag<MTE2_V>(buf)                ← 块 b 的 DMA 完成
    Cast(raw, rawH{buf}, al*2)           ← 解码 fp16→fp32
    if (b+2<nb) SetFlag<V_MTE2>(buf)     ← 允许块 b+2 覆盖 rawH[buf]
    if (b+1<nb): WaitFlag<V_MTE2>(1-buf); DataCopy(rawH{1-buf}, 块 b+1); SetFlag<MTE2_V>(1-buf)
    投毒 c0/c1[pf,al) → PipeBarrier<PIPE_V> → Gather×2 → PipeBarrier<PIPE_V>
    Adds(ixb, idt, nbase, nvu) → PipeBarrier<PIPE_V>   （raw 已死，前 16 KB 复用）
    for q in 0..nq-1: 5 条算术 + CompareScalar + (V_S) + GatherMask + 写回
```

**配对证明**（每种 flag 的 Set 与 Wait 一一对应，`_prefire_check` 的 12 条 warn 就是这 12 个点）：

| 事件 | Set 位置 | Wait 位置 | 语义 |
|---|---|---|---|
| `MTE2_V(buf)` | 预取/块 b 的 `DataCopy` 之后 | 块 b+1 顶部（`buf` 同号） | DMA 写完 → 允许 `Cast` 读 |
| `V_MTE2(buf)` | 块 b 的 `Cast` 之后，**仅当 `b+2<nb`** | 块 b+1 预取前（id `1-buf`） | `Cast` 读完 → 允许覆盖 `rawH[buf]` |
| `V_S(0)` | 每次 `GatherMask` 之后 | 紧随 | 压实结果 + `selv` 对**标量**可见 |
| `S_V(0)` | 续填路标量循环之后 | 紧随 | 标量写过的 `o1i` / 读过的 `tmp` 不被后续向量指令挤到前面 |
| `V_MTE3(0)` | 两次 `Cast` 之后 | 紧随 | `Cast` 写完 UB → 允许 `DataCopyPad` 读 |
| `MTE3_V(0)` | 两次 `DataCopyPad` 之后 | 紧随 | 落盘读完 → 允许下一轮向量写 |

`nb=1/2/4` 三种情形逐个数过：`MTE2_V` 的 Set 数 = Wait 数，`V_MTE2` 的 Set 数 = Wait 数
（`nb=1` 时不发 prologue `SetFlag<V_MTE2>`，`nb=2` 时块 0 不发 `SetFlag<V_MTE2>(0)`）⇒ **无悬挂 flag**。

### 3.3 每查询（`q`）

```
Adds(d2,c0,-yv0[q],al); Mul(d2,d2,d2,al); Adds(tt,c1,-yv1[q],al); Mul(tt,tt,tt,al); Add(d2,d2,tt,al)
CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al); PipeBarrier<PIPE_V>
if ctv[q]==0:  Duplicate(tmp,-1,kk); PipeBarrier<PIPE_V>; GatherMask(...); V_S
               if selv>0: Adds(o1i[q*kk], tmp, 0, kk);  ctv[q]=min(selv,kk)      ← 整行定长覆盖
else:          GatherMask(...); V_S; take=min(selv, kk-ctv[q]);
               标量 o1i.SetValue(q*kk+ctv[q]+t, tmp[t]) for t<take;  ctv[q]+=take; S_V
```

* `al = ceil64(valid)`、`nvu = valid`（与父包 L1183–1184 **同定义**）⇒ `CompareScalar` 的 64 对齐满足，
  `[valid, al)` 由 §3.2 的投毒段给 `GRID_FAR`。
* 行满（`ctv[q] >= kk`）的查询**只跳过自己的向量**，不跳出块循环（理由见 §4(b)）。

### 3.4 first-K 契约

命中按「块序 ↑、块内 lane ↑」生成 ⇒ **就是扫描序**；每行游标 `ctv[q]` 只吃 `min(popcount, kk-ctv[q])`
⇒ 前 K 个命中恒落在最早的槽，**截断顺序与基线逐位相同**（不靠"写序恰好对"）。
空槽恒为 `(-1,-1)`：`j` 列由开循环前的 `Duplicate(o1i,-1,nslot)` 铺底，只有命中槽被覆盖；
`i` 列由收尾的 `Duplicate(o0i,-1,nslot)` + 按 `ctv[q]` 定向填充。

### 3.5 收尾（`i` 列 → 加宽 → 落盘）

```
Duplicate(o0i,-1,nslot); PipeBarrier<PIPE_V>
for q: c8 = ctv[q] & ~7;  if c8>0: Duplicate(o0i[q*kk], qs0+q, c8)
PipeBarrier<PIPE_ALL>
for q: scalar o0i.SetValue(q*kk+t, qs0+q) for t in [c8, ctv[q])     ← 尾段 < 8 槽
PipeBarrier<PIPE_ALL>; Cast(o0l,o0i,CAST_NONE,nslot); Cast(o1l,o1i,...); V_MTE3; DataCopyPad×2; MTE3_V
```

`by==1 ∧ !ignSame` ⇒ 一条查询的全部命中行号都是 `qs0+q`，所以 `i` 列**不需要逐命中取号**。

### 3.6 32 B 纪律（把所有向量写逐个列出来，$8 \mid \text{基址},\ 8 \mid \text{长度}$）

| 向量写 | 基址 | 长度 | 为什么合纪律 |
|---|---|---|---|
| `Duplicate(o1i,-1,nslot)` / `Duplicate(o0i,...)` | `oO1I/oO0I` ≡ 0 (mod 512) | `nslot=nq*kk` | `kk%8==0`（闸 10）⇒ `8 \| nslot` |
| `Adds(o1i[q*kk], tmp, 0, kk)` | `q*kk` | `kk` | 两者都是 8 的倍数 |
| `Duplicate(o0i[q*kk], qi, c8)` | `q*kk` | `c8 = ctv & ~7` | **显式向下取到 8 的倍数**（v1973 的坑就是这里） |
| `Duplicate(c0[pf], GRID_FAR, pfl)` | `pf = floor(valid/64)*64`（256 B 对齐） | `pfl ∈ {0,64}` | `al-pf` 恒为 64 的倍数 |
| `Adds(ixt[sp], ixt, sp*8, c8)` 倍长建表 | `sp ∈ {8,16,…,2048}` | `c8 = ceil8(min(NB-sp, sp))` | `sp+c8 ≤ 4096` 恰好贴 `ixt` 容量 |
| `Adds(ixb, idt, nbase, nvu)` | `oRAW`（512 B 对齐） | `nvu`（**可能不是 8 的倍数**） | 硬件按 32 B 粒度最多写到 `ceil8(nvu) ≤ 4096` ⇒ **仍在 `ixb` 的 4096 槽内**；且 `GatherMask` 只读 `< nvu` 的掩码位 |
| 标量尾（`o0i` 尾段、续填路） | — | **< 8 槽** | 只走 `SetValue`，不碰向量粒度 |

⇒ 上一发 `v1973` 的两处 `ACL 507035` / 行尾 `-1` 越写根因（目的基址非 8 倍数、长度非 8 倍数）
在结构上被消掉；**不是**靠"本地看不出来"赌过去的。

---

## 4. 与上级设计书的四处分歧（都是有意为之，逐条论证）

**(a) 块内读 `selv` 用 `SetFlag/WaitFlag<V_S>`，而不是 `PipeBarrier<PIPE_ALL>`。**
`PIPE_ALL` 会把**在飞的那条 `MTE2` 预取一起排干** ⇒ 双缓冲当场失效，"每块省一半等待"的账全部作废。
`V_S` 是 v1942 L1152–1153 真机在跑的形态（`SetFlag<V_S>(0); WaitFlag<V_S>(0);`），
且它保证的是「此前所有 V 指令完成」而不仅是"最后一条" ⇒ 也覆盖了「上一条查询用 `Adds` 写了 `o1i`」
与「本查询要用标量读 `tmp` / 写 `o1i`」之间的全部冲突。

**(b) 查询全部退休（`ctv[q]>=kk`）时**不**提前跳出块循环。**
提前跳会在双缓冲里留下**无配对的 `SetFlag<MTE2_V>`**；那是同核后续代码（或下一发里的别的臂）
会误食的隐性竞态。c3 的 `h≈37 < k=64` **永不填满**（`build/c3_hunt/REPORT.md`），这个 break 的
收益恒等于 0 ⇒ 用"结构上无悬挂 flag"换"理论上省几微秒"，划算。

**(c) 在设计书之外**新增**一条闸 `nq <= F2_QMD(32)`。**
设计书的 `nq*kk <= 2048` 在 `kk=8` 时允许 `nq` 到 256，而 `ctv/yv0/yv1` 三个栈数组只有 32 槽
⇒ 不加这条闸就是**栈溢出**（这是加固，不是放松）。判题 `m ∈ [700,1210]`、`bn=40` ⇒ `nq ∈ [18,31]`，
`m=768` 时 `nq ∈ {19,20}` ⇒ 闸恒通过。

**(d) 没有造 `RadiusWiden32To64`（v1973 发明的那个函数）。**
v1942 **L1431–1442** 的本地门禁 shim 里已经有 `Cast(LocalTensor<int64_t>, LocalTensor<int32_t>&)`
重载 ⇒ 直接写 `Cast(o0l, o0i, RoundMode::CAST_NONE, nslot)`（L2505）即可**本地与判题机逐字同一份代码**。
⇒ v1973 里那条 `#if defined(FPGATE_LAND)` 分叉在这里消失，**盲点减一**。

---

## 5. 为什么不是已闭方向（逐条对 AGENTS §0.5）

| 已闭条目 | 本包是否踩 |
|---|---|
| ④ 写端 = 「命中先攒进 UB、再按输出行分段落盘」= burst sink（`v372` 起 8/8 在跑） | **不踩**。本包不是"换一种批量 `DataCopy`"：它把**逐命中标量槽写**整族删掉（行内游标 + 定长向量覆盖），落盘仍是同一处 `DataCopyPad`。§0.5-④ 关的是"只换布局/只换批量 API"，机制不同。 |
| ④ 空槽预填（`v649/v650/v608`） | **不踩**。铺底只做 2 次（整核一次 `nslot`），不是"靠空槽比例吃收益"的窗口化预填。 |
| ④ `NB` 一刀切 512 已否 / `NB 4096` 是**已双发复现的真机制**（§0.7-1） | 用的是真机制那一侧，**且带门**（设计书要求）。 |
| ③ 流水/屏障 = 「换原语」≈0.08（§0.5-3） | **不踩**。本包没有"减少屏障数量"的说法；`PipeBarrier<PIPE_V>` 数量与父包同量级（每查询 1 道）。 |
| ② `blockDim` / 核数 / 启动 | **不毛**。host 一行没改。 |
| ⑤ 造表向量化整族（`v365/370/371/640`） | **不碰**。造表只是"一次 `Adds<int32>` 倍长"，形态逐字抄 v1942 L2105–2117（`v719` 已证 `Adds<int32>` 是活的）。 |
| ⑰ FMA / fp16 打包 / 块级 AABB / 一维 F2 桶 / 标量 qgrid | **全不碰**。算术链与父包逐字节相同（`Adds/Mul/Adds/Mul/Add`，无 FMA）。 |

---

## 6. 预期增益与**预登记判据**

分数按 `score = 100/(1+ln(t/tbest)/ln1.5)` **四步走**（比值 → ÷0.405465 → +1 → 100÷）。
`tbest(c3) = 71.374 / 2.205 = 32.37 µs`（由 v1962 那一发的倍数反解）。

| c3 读数 | `t/tbest` | `ln/ln1.5` | score | 单格 Δ | 均分 Δ |
|---|---|---|---|---|---|
| 71.374（基线） | 2.205 | 1.9497 | **33.90** | — | — |
| 55.0 | 1.699 | 1.3078 | **43.28** | +9.4 | +1.17 |
| 48.0 | 1.483 | 0.9714 | **50.73** | +16.8 | +2.10 |
| 43.7 | 1.350 | 0.7398 | **57.48** | +23.6 | +2.95 |
| 38.0 | 1.174 | 0.3956 | **71.65** | +37.8 | +4.72 |

**预登记判据（发炮后照这个判，不许事后改口）：**

* **成功**：`c3 ≤ 55.0 µs` **且** 8/8 Pass ⇒ 认机制兑现（预期落点 38–48）。
* **部分**：`55.0 < c3 ≤ 65.0` ⇒ 方向对、量不够，保留并继续压写回（下一步是把 y 侧也搬进块内）。
* **反证 / 回滚**：`c3 > 68.0`（≈ 基线 −5% 以内，含体积税）**或** 任一格 `WA/RE`
  **或** `c1/c2/c7/c8` 任何一格比**同夜重交基线**慢 > 2%（`NB 4096` 的 UB 位移税，§5-5）。
* **判定前提**：必须与**同夜重交的 `v1942` 基线逐格比**（不许拿几天前的台账比，AGENTS §5-5）；
  `c2` 是窗口计，若只有 `c2` 动而 `c1` 不动 ⇒ 先怀疑窗口（§0.6）。

---

## 7. 本地门禁读数（**只证语义**，不是性能）

### 7.1 `build/v1976_c3/test_v1976.py`（判题拓扑 `bn=40`，8 用例，9.0 s）

| 用例 | n | m | k | h | A==B | 核触发 | `u` | `tk` | Σnq==m | golden |
|---|---|---|---|---|---|---|---|---|---|---|
| `c3-k64-h73` ★判题主形 | 16384 | 768 | 64 | 70.7 | ✓ | **40/40** | 2993 | 47574 | ✓ | `full-none-global-scan` 0 差 |
| `c3-k64-h30`（8 的倍数边界） | 16384 | 768 | 64 | 29.6 | ✓ | 40/40 | 3072 | 22732 | ✓ | 0 差 |
| `c3-k64-h200`（第 2 块即满） | 16384 | 768 | 64 | 189.2 | ✓ | 40/40 | 1564 | 49152 | ✓ | — |
| `c3-k32-h22`（跨块续填） | 16384 | 768 | 32 | 21.7 | ✓ | 40/40 | 3072 | 16675 | ✓ | 0 差 |
| `c3-k16-cross` | 16384 | 768 | 16 | 11.3 | ✓ | 40/40 | 3067 | 8579 | ✓ | — |
| `c3-k8-slot`（`c8==0` 分支） | 16384 | 768 | 8 | 2.6 | ✓ | 40/40 | 3071 | 2016 | ✓ | — |
| `c3-n20000-k16`（末块 3616 点） | 20000 | 512 | 16 | 13.3 | ✓ | 40/40 | 2507 | 6540 | ✓ | — |
| `gate-k72`（fail-closed） | 16384 | 768 | 72 | 70.6 | ✓ | **0/40** | 0 | 0 | ✓ | — |

* `u` = 实际执行的 `GatherMask` 次数（每 `(查询,块)` 一次）；`tk` = 实际物化的槽数。
  `u < nq·nb` 的差额就是**退休**省下的单位（例：`c3-k64-h73` 3072−2993 = 79）。
* `gate-k72` 的 `gate=[9]` 证明 `k>64` 走到**第 9 道闸**被拒、新臂 0 次执行，输出仍与标量链逐字节相同。
* `填槽 A = 理论` 一列全等（如 47574 = 47574）⇒ **截断顺序与几何命中数一致**，没有多填/少填。
* 逐字节判据：**A（不给 `RADIUS_HAVE_VEC` 的标量链）== B（新臂）**，8/8 全等。

### 7.2 常设五门（全部 `bn=1`，只证语义）

| 门 | 结果 |
|---|---|
| `build/_suite_vec.py v1976-c3-fastgrid` | **PASS**（29/29） |
| `build/_suite_cells.py v1976-c3-fastgrid` | **PASS**（8/8） |
| `build/_suite_seg.py v1976-c3-fastgrid` | **PASS**（13/13） |
| `build/v1032_pc.py v1976-c3-fastgrid 40` | **PASS**（8/8，`bn=40`） |
| `build/_prefire_check.py --parent=ops/radius/v1942-cells-novs` | **PASS**（0 err / 12 warn，新增 313 行） |

### 7.3 `check_scope.py --check` —— **FAIL，但与本包无关（已核）**

```
[FAIL] 分支变了：overnight/radius-overnight-1121 -> main
[FAIL] 受控文件被改：2_roxy/TRANSCRIPT.md / AGENTS.md / README.md / build/** …（4319 条）
handoff/gpt 内改动 : 55893
```

原因：该脚本的基线是 **2026-11-23T21:49** 的快照，而本工作树**整夜未提交**（`git log -1` = `6355060e`，
419 个 `ops/radius/**` 全是未跟踪）。**不是本包造成的**，三条证据：

1. 父包 `ops/radius/v1942-cells-novs/op_kernel/radius.cpp` 的 md5 **仍是 `28DB…28C9`**（未被改）；
2. `git status --porcelain -- ops/` 里**没有一个 `M`**，只有 `??`（新目录）；
3. 本包新增全部落在允许区：`ops/radius/v1976-c3-fastgrid/`、`build/v1976_c3/`。

⇒ 结论：**交付本身合规，`check_scope` 的 FAIL 是环境（未提交的工作树 + 旧基线）状态**，请在合并入账后再跑一次。

---

## 8. 盲点登记（本地绿 ≠ 真机不炸）

1. **本地 shim 不模拟 32 B 落盘粒度**：`Duplicate`/向量写"按 32 B 落、不按 calCount 截断"这条
   **只在真机生效**。本包靠 §3.6 的**结构论证**（$8\mid$ 基址、$8\mid$ 长度）+ 尾部 ≤7 槽走标量来保证，
   `_suite_*` 的 8/8 全绿对这一点**零信息量**。
2. **`Gather` 的写是否严格截断到 `calCount`**：本包沿用父包 L1226–1236 的「先投毒 `[pf,al)`、再 `Gather [0,nvu)`」
   顺序，该顺序在判题机 8/8 Pass（c4/c5/c6 的 `n` 不是 2048 的整数倍，部分块天天在跑）
   ⇒ 这是**继承来的不变量**，本机不能复验。
3. **flag 编号**：`MTE2_V(0/1)`、`V_MTE2(0/1)`、`V_S(0)`、`S_V(0)`、`V_MTE3(0)`、`MTE3_V(0)` 与父包同名同号，
   但**与我们互斥**（本臂 `return true`，`RadiusGridScan` 不再执行）；`_prefire_check` 只给了 WARN。
4. **冷热/体积税**：新增 313 行在 `if constexpr` 里，但**模板实例化在 `D=2 && fp16 && !SMALL_US` 下多了一份**；
   `c1/c7`（同为 fp16，但 `SMALL_US` 或 `n<2048`）理论上不实例化它 ⇒ 体积税应≈0，**需真机逐格确认**（§6 的判据已含这条）。
5. **`if constexpr (!SMALL_US && DD == 2 && FP16)` 的丢弃语义**：`DD=3`/`fp32` 实例化下这段被丢弃，
   不产生第二份代码 —— 但本地门禁对 `tiling_key_*.h` 与模板丢弃**零校验力**（AGENTS §4(d)）。
6. **`nq<=32` 闸在 `bn=1` 下必被拒**（`bn=1` ⇒ `nq = m = 768 > 32`）⇒ 常设五门**永远不会**执行新臂。
   这也正是必须另建 `bn=40` 专项门禁的原因（AGENTS §9-⑳）。

---

## 9. 发炮动作（若批准）

```powershell
python -X utf8 -B build\_prefire_check.py --parent=ops/radius/v1942-cells-novs ops/radius/v1976-c3-fastgrid
python -X utf8 -B build\_suite_vec.py v1976-c3-fastgrid
python -X utf8 -B build\v1976_c3\test_v1976.py          # 判题拓扑 bn=40，9 s
python -X utf8 -B tools\cannjudge.py submit ops\radius\v1976-c3-fastgrid
```

发炮后**先比逐格 µs**（`c3` 与同夜重交的 `v1942` 基线），再按 §6 的三档判据落账；
**不要把本文件里的 38–48 µs 当成读数** —— 全程 `[UNVERIFIED]`。
