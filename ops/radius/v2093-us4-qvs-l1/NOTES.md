# v2093-us4-qvs-l1 —— µs 四格的四件杠杆合包（L1 核数 / L2a spin / L2b 入口延迟读 / L2c 掩码提前 / q-vs 压实段批发射）

> **sid = 未发**（本包只在本机过门禁，没有提交判题；不许借别的包的 sid）。
> 本地一切读数只证**语义**，不证性能（AGENTS §7「仿真只能证语义」）。

## 1. 血统与 md5

父包 **`ops/radius/v2072-t11-combo`**（判题机 8/8 Pass 的 combo 基线），整目录复制后只动 2 个 `.cpp`；
两个头文件**逐字节未改**。

| 文件 | 本包 B | md5 | 父包 B | 改动 |
|---|---|---|---|---|
| `op_host/radius.cpp` | 20 054 | `f7c456488d92f49ffab7f96e99eda930` | 19 091 | 2 处（L1 / L2a） |
| `op_kernel/radius.cpp` | 253 901 | `d96163284d4f769a6617fb52db219f45` | 251 421 | 5 块（L2b / L2c / q-vs / 插桩） |
| `op_kernel/radius_tiling.h` | 1 562 | `1036a15004028cf2b3069319c56a7618` | 1 562 | **0**（同 md5） |
| `op_kernel/tiling_key_radius.h` | 3 430 | `afada4ae46bf3485043760dd0bd40bde` | 3 430 | **0**（同 md5） |
| **合计** | **278 947** | — | 275 504 | +3 443 B（上限 399 360 B，余量 120 413 B） |

CRLF = **0**（四个文件全数过）、`workspace_bytes = 0`、上传面仍是那 4 个文件。

## 2. 唯一变量（逐条到文件:行）

### 2.1 L1 · `op_host/radius.cpp` L206–217 —— µs 四格的 `cap` 从常数 20 改成 `min(20, ceil(m/2))`

```cpp
int32_t cap = wide_axis ? block_dim : 20;                       // ↓ 原样保留（ms 三格走这行）
if (!wide_axis) {                                               // 新增：只对 SMALL_US 生效
    const int64_t halfm = ((m > 0) ? (m + 1) : 1) / 2;          //   = ceil(m/2)，m=0 保 1
    cap = (halfm < 20) ? (int32_t)halfm : 20;
    if (cap < 1) { cap = 1; }
}
if (cap < block_dim) { block_dim = cap; }                       // ↓ 以下父包原样
```

依据：判题机 `t(B) = t0(B) + prep + ceil(m/B)·body`，**每块 ≈ 0.363 µs**（AGENTS §0.5-2，sid `6b08453f85ad43bbe088bde3`）。
⇒ **只要 `ceil(m/B)` 不变，少开块就是纯赚**。m=28（c2/c8 画像）：`B=20 ⇒ ceil(28/20)=2`、`B=14 ⇒ 2`
⇒ **省 6 块 ≈ 2.18 µs，机身一档不增**；m=75（c1/c7）：`ceil(75/2)=38 ⇒ min(20,38)=20` ⇒ **一个字节都不变**。
代价面只在 `m ≤ 20`（`ceil(m/B)` 由 1 变 2），由门禁的 `m=1/2/3/19/20/21` 六条边界覆盖并逐条列出。
纯算术复核见 §5.4（`m=28` 行），**注意那是公式复刻，不是 host 执行**。

### 2.2 L2a · `op_host/radius.cpp` L137–142 —— 把 `spin` 真正写进 tiling

父包 L137–142 是一整条**只算不写**的死链（`uint32_t spin = 0u; … spin = mw;`），`tiling->spin` **从未被赋值**
⇒ 该字段是未初始化数据；而 kernel 入口 `fastOK` 要求 `tvSpin == 0u` 才开直扫臂（kernel L4836-4841）
⇒ 平台若不清零，整条快路被**无意义地关掉**。本包写死 `tiling->spin = 0u;`（L142）。
**不调 `SetScheduleMode(1)`**：T17 已用 40 核 c3–c6 全线变慢证伪（父包 L211–223 的注释块原样保留为记录）。

### 2.3 L2b · kernel L4816–4823 / L4895 / L4938 / L4942 —— 入口不再预读用不上的 tiling 槽

父包在入口块里**无条件**读 12 个槽（含 `tvIgn = GetValue(7u)`、`tvQblk = GetValue(11u)`），
但这两槽只有「快路真进臂」或「真回退建 `tiling_data`」时才用。本包：
删掉 `tvIgn`/`tvQblk` 两个声明与两处预读；`LocalTensor<uint32_t> tilUb(...)` 从 `{ }` 块**提到函数作用域**
（否则回退分支读不到）；进臂时读一次 `ignW`（L4895），回退时各读一次（L4938 / L4942）。
`tvSpin` 仍**急读**（`fastOK` 要靠它，急读是必须的）。
安全性：`RadiusSmallDirect` 的六道闸（L2278–2308）全部 `return false` 且**在写任何 UB 之前**
⇒ 回退路径读到 `tilUb` 时它的内容仍然有效。

### 2.4 L2c · kernel L2428–2435 / L2460 —— `DD==2` 的掩码常量提前到点 DMA 等待之前

`Duplicate(pmsk, 0x55555555/0xAAAAAAAA)` 从 `Cast` 之后搬到「点/查询 DMA 已发、`PIPE_ALL` 未到」的位置：
那道 `PIPE_ALL` 同时承担 S→V(`ixf`) 与 V(掩码写)→`GatherMask`(读掩码) 两道序 ⇒ 后面那道**独立的**
`PipeBarrier<PIPE_ALL>()` 删除（2 道 → 1 道），且 `Duplicate` 与在飞的 MTE2 重叠。
`pmsk` 落在 `oIX`，与点/查询 DMA 的落点（`oRAW`/`oRAWH`/`oYDC`）不相交 ⇒ 不需要额外屏障。

### 2.5 q-vs · kernel L2570–2603 —— 压实段从「每查询三段」改成「整批三段」

父包压实段是 `for t in 0..rem`：每条查询 `Duplicate → 3×PipeBarrier<PIPE_V> → GatherMask → Adds`
⇒ **3·rem 道 `PIPE_V`**（c1 画像 `rem=4` ⇒ 12 道/核）。本包把 `rem` 条查询的同类 op 排成三段：
一次预填（`rem` 个 `Duplicate`，落点 `tmpf[t*asw]`）+ **1** 道 `PIPE_V` + `rem` 次 `GatherMask` +
**1** 道 + `rem` 次 `Adds` + **1** 道 WAR ⇒ **3 道/核**，`3·rem → 3`。
三条硬约束由构造保证：① 各行落点 `t*asw`，`asw >= as >= al >= nvu` ⇒ 互不相交（无 WAR 竞争）；
② 每条查询仍只预填 `kk8` 格 ⇒ **不放大 lane**；③ `batchMask=false`（`rem==1`）时与原路径逐 op 同形。

> **⚠️ 与 v2068（T10 判题负结果）的区别**：`v2068-us4-fast` 把预填长度取成 `tl`（4096）⇒ lane ×rem 白做，
> c1 `7.117→7.387`、c7 `7.427→7.737`、c8 `6.963→7.457`，已回滚。**本包只合并屏障，不放大 lane。**

### 2.6 插桩（**只在门禁 TU 里存在**）

kernel L2269–2275 四个 `static long long g_v2093_qv_*`，包在 `#ifdef V2093_QVPROBE` 里；
L2598–2602 自增也包在同一个 `#ifdef` 里。**提交构建没有这个宏 ⇒ 0 字节、0 条指令**。

## 3. 为什么不是已封方向

| 已有结论 | 本包的处理 |
|---|---|
| `bx >= 1` 直扫入口（v2083/T15）在 c2 上 TLE | **`fastOK` 仍是严格 `tvBx == 1u`**；`RadiusRunSegVecF32`（c2 生产臂）**逐字节未碰**，门禁 `A≡Apar` 兜底 |
| `SetScheduleMode(1)`（T17）40 核全线变慢 | 不调，只写 `spin = 0u` |
| 门禁全跑 `bn=1` 对核数敏感分支零覆盖（AGENTS §9 ⑳） | 本门禁**按判题拓扑跑 `bn=14/20/40`**，并给 `hit+fb+skip == bn` 逐核核账 + `Σnq == m` |
| 「`blockDim=20` 最优」 | 那是 `v940` 机身的标定，且**从未扫过 8–12/14**（AGENTS §0.5-2）；本包只对 `!wide_axis` 按 `m` 降 cap，ms 三格不动 |
| 屏障数不是主要成本（一道 ≈1.04 cycle，AGENTS §0.5-3） | **本包不为 q-vs 报任何 µs 收益**（见 §6 的预登记）；它是结构清理 |

## 4. UB 预算（不变）

`uEnd = 166 016 B ≤ 188 KB`，与父包**逐字节同布局**：
q-vs 只改 `tmpf` 的**使用偏移**（`tmpf[0]` → `tmpf[t*asw]`，`t*asw + al <= 4096` 由 `Tb = min(4, 4096/as)` 保证），
不新增张量；L2c 只在 `pmsk`（`oIX`）里写，不新增张量；L2b 只把 `tilUb` 的**声明**提到块外，不新增偏移。
`workspace_bytes` 仍为 0（AGENTS §3 ②：任何非零 workspace 固定罚 ≈1.1 ms）。

## 5. 门禁（本机 CPU 语义模拟）

**脚本**：`build/v2093_gate/gate_v2093_us4.py`（新建；驱动 `build/v2093_gate/drv2093.cpp`，
shim `build/research/2dtile/shim2dt.h` + `build/v2083_gate/_sortstub.h` 补排序模型）。

三列同一个二进制靠 argv 的 `mode` 选入口：
**A** = `RadiusRunRange<DD,FP16>`（生产臂）、**B** = 复刻 `radius()` 入口快路 + `RadiusSmallDirect(...,entryFull=true)`
（decline 则**逐位回落** A）、**G** = `radius_ref` 的 `window='full'` 格（朴素全扫 `[0,N)`、升序、全局 j = 判题 golden）。
两个 exe：**child**（本包，`-DV2093_QVPROBE`）/ **parent**（v2072，无该宏）⇒ 同一行既可 `B≡G` 又可 `A/B ≡ 父包`。

### 5.1 结果：`RESULT: PASS`，**89 条（用例 × bn）0 条不合格**

```
汇总：89 条（用例 × bn）；不合格 0 条；q-vs 插桩合计 qvb=1555 qvm=1324 qvq=4275 qvs=8160
RESULT: PASS
```

自上而下四类判据（每条都要过）：
1. `B(child) ≡ B(parent)` **逐 token**、`A(child) ≡ A(parent)` **逐 token** ⇒ 直扫臂与生产臂都没变；（89/89）
2. `hit + fb + skip == bn`（逐核核账）；engage 用例 `Σnq == m` 精确相等；
3. engage 用例：`B ≡ G`、`fb == 0`、`hit == eff`（**每个有工作的核都进臂**）；
4. decline 用例：`hit == 0`、`fb == eff`（fail-closed），`by == 1` 时还要 `B ≡ G`。

### 5.2 用例矩阵（`m`/`n`/`k`/dtype/`bn` 全表）

| 类 | 形状 | `bn` | 结果 |
|---|---|---|---|
| c1 画像 | fp32 D=3 单批 m=75，n∈{128,256,512,1024,2048} × k∈{8,16,32,64} | 20 | 20/20 全绿，`hit=20 fb=0` |
| c7 画像 | fp16 D=3 单批 m=75，同 20 组 | 20 | 20/20 全绿 |
| c8 画像 | fp16 D=2 `bx=1 by=2` m=28，n∈{128,256,512,1024} | **14 与 20** | 8/8 全绿（`bn=14` 也 B≡G） |
| c2 画像 | fp32 D=2 `bx=2 by=2` m=28，n∈{128,256,512,1024} + `bx2by1-k64` | **14 与 20** | 10/10 fail-closed（`hit=0 fb=eff`） |
| 边界 `m` | 1/2/3/19/20/21/24/28/39/40/41 | 20 | 11/11 全绿 |
| 边界 `k%8≠0` | k=25(m=64) / k=31 / k=63 / **k=25(m=75)** | 20 | 前三条 engage 全绿；`m*k` 奇 ⇒ `o1` 非 64 B ⇒ **必 decline**（父包既有闸） |
| 边界 其它 | `ignSame=1`、`r=0`、空 y 批、空 x 批、n=65/127/130/1022/2043/4096、k=65、`bn=1/8/40` | 见脚本 | 全部符合预期 |

### 5.3 q-vs 触发计数（证明新段**真跑了**，不是"相同即零证据"）

| 用例 | `qvb`/`qvm`/`qvq`/`qvs` | 读法 |
|---|---|---|
| c1/c7 `n<=1024`（`as<=1024 ⇒ Tb=4, rem=4`） | **20 / 20 / 75 / 180** | 每核 1 轮、每轮 4 条查询 ⇒ 屏障 `12→3`，25 核·次全兑现 |
| c1/c7 `n=2048`（`Tb=2 ⇒ rem=2`） | **40 / 35 / 75 / 105** | 每核 2 轮（第 2 轮 `rem=1` 不省） |
| c8 `bn=14` | 14 / 14 / 28 / 42 | 每核 2 条查询一轮 |
| c8 `bn=20` | 20 / 8 / 28 / 24 | 8 个核分到 2 条查询，其余 1 条 |
| 合计（89 条） | **1555 / 1324 / 4275 / 8160** | `qvm > 0` 且有 `nq≥2` 的用例**全部**触发 |

判据：凡 `nqmax >= 2` 的 engage 用例，`qvm <= 0` 直接判 FAIL ⇒ 本表就是"新段真执行"的证据。

### 5.4 `bn` 不变性（L1 的安全性前提）+ L1 公式复核

L1 只改「开几个核」，**不许改输出** ⇒ 同用例换 `bn`，A 列必须逐 token 相等。实测 10 个多 `bn` 用例
（c2×5、c8×4、空 y 批）**全部 `A@14 ≡ A@20`**，且 `B@14 ≡ B(parent)@14` 也成立。

公式复刻（**不是 host 执行**，host 侧只过语法）：

| m | bn_new | bn_old | ceil_old | ceil_new | Δ块 | 结论 |
|---|---|---|---|---|---|---|
| 1 | 1 | 1 | 1 | 1 | 0 | 不变 |
| 20 | 10 | 20 | 1 | 2 | 10 | 机身 +1 档（已知代价面） |
| **28** | **14** | **20** | **2** | **2** | **6** | **纯赚 ≈2.18 µs** |
| 39/40/41 | 20 | 20 | 2/2/3 | 2/2/3 | 0 | 不变 |
| 75（c1/c7） | 20 | 20 | 4 | 4 | 0 | **不变（本包对 c1/c7 的 L1 是 no-op）** |

### 5.5 其它门

- `python -X utf8 -B build/_prefire_check.py ops/radius/v2093-us4-qvs-l1 --parent=ops/radius/v2072-t11-combo`
  ⇒ **`[OK ] 0 err / 0 warn`，`RESULT: PASS（可发）`**，差分 47 行（首轮只报 `E C1 缺 NOTES.md`，本文件补上后通过）。
- **ZERO** `(float)(<无符号>)`（AGENTS §4-7）：本包新增代码无任何浮点↔无符号强转，`kAli` 支的 `(float)` 全是父包原文。
- 32 B 写粒度：`al % 256 == 0`、`as = (al+255)&~255`、所有 `Duplicate/Adds/GatherMask` 的基址都落在 `t*asw`（`asw` 是 256 的倍数）。
- `PipeBarrier<PIPE_V>()`：q-vs 的三段之间**各一道**（预填→Gather / Gather→Adds / Adds→下一轮预填 WAR），
  同张量相邻向量读写无一裸露。

## 6. 预期增益与**预登记判据**（发炮前写死，不许事后改）

**唯一可测收益来自 L1**（c2/c8 各 `−6` 块 ≈ `−2.18 µs`，需 `m(c2/c8)=28`；`m ∈ [21,39]` 时
`bn = ceil(m/2) ⇒ 省 (20−bn)·0.363 µs ∈ (0, 3.27] µs`）。
**q-vs 的预期 µs 增量 ≈ 0**（省 `3·(rem−1) = 9` 道 `PIPE_V`×1.04 cycle ≈ 9 cycle ≈ 0.007 µs，在噪声下不可读）
⇒ **不许把它算成正收益**，它的价值是"压实段屏障从 `O(rem)` 降到 `O(1)`"这个结构事实。
`L2b/L2c` 同理：`L2c` 省 1 道 `PIPE_ALL`（≈1.04 cycle），`L2b` 省 2 次 UB 标量读（≈7.4 cycle/次）⇒ 都在噪声内。

| 预登记 | 判据 |
|---|---|
| 主收益 | **c2 与 c8 各下降 ≥ 1.5 µs**（同一发读数） |
| 不许伤的格 | **c1/c7 必须不动**：位移 > +0.10 µs ⇒ 判本包引入负作用 |
| 反证条件 A | c2 变慢 > +0.4 µs（c2 是全表最灵敏的窗口计，±0.18 µs） |
| 反证条件 B | 若 c2/c8 **无变化** ⇒ `m(c2/c8) ∉ (20,39]` ⇒ L1 对判题无效，记结构结论、**不许硬编 shape 追分** |
| 不许当证据 | 本机任何 µs；`_suite_vec.py` 类语义门禁的"全绿" |

## 7. 本地盲点（写死，不许当已验证）

1. **入口 `radius()` 本体（TilingKey 三分支）与 `KernelRadius::Process()` 在 `[CORE-END]` 之后**
   ⇒ 本地 TU 只编核体；`fastOK` 里 `tvBx/tvSpin/tvN/tvK/tvD/tvR/tvR2` 的**真值来源**（tiling GM）只在真机覆盖。
   本门禁用驱动按同一套闸复刻，**但那是复刻，不是执行入口**。
2. **L1 的 host 代码本机只过语法**（`build/_prefire_check.py`），`SetBlockDim` 的真实核数只在判题机可见。
3. **q-vs 的 `tmpf` 行偏移**：本地 shim 不模拟 32 B 写粒度与 UB bank 冲突 ⇒ `t*asw` 的不相交性由**算术**保证
   （`asw >= as >= al >= nvu`），真机需一次 c1 直扫读数确认为非负。
4. **`v2072` 的 `spin` 字段是否真的未初始化**：取决于平台是否清零 tiling GM；本包写死 `0u` 后两种情形都对，
   但"父包因此丢了快路"这件事本机证明不了。
5. 性能**一个字都没测**（AGENTS §7）。

## 8. 复跑命令

```
python -X utf8 -B build/v2093_gate/gate_v2093_us4.py            # 期望 RESULT: PASS，89 条 0 不合格
python -X utf8 -B build/_prefire_check.py ops/radius/v2093-us4-qvs-l1 --parent=ops/radius/v2072-t11-combo
```
