# v2605-us4-break5 —— µs4 破 5 µs：把 `v2596` 的入口预判表 **并进** 现役最强包 `v2597-c3vec`

> **一句话**：`v2605 = v2597-c3vec（现役判题最强，c1 6.750 / c2 6.523 / c7 7.347 / c8 7.043 µs）
> ＋ v2596-us4fast 的入口预判表（P1）与屏障换 flag（P2）`。
> 相对现役最强包，**多出来的唯一东西就是 P1+P2**；相对 `v2596`，多出来的唯一东西就是 `c3vec`。
> 预期 **−0.13 ~ −0.20 µs**（四格同向）`[UNVERIFIED]`——**不是 5.0 µs，也到不了 5.0 µs**（理由见 §7）。

---

## 1. 血统与 md5

```
v2571-yub  (kernel c362617b…  366099 B / host b1388428…  23620 B / tiling 1036a150… 1562 B / key afada4ae… 3430 B)
├── v2596-us4fast  (kernel a9eb69c3… 346338 B / host eafbc7ac… 30219 B / **P1 表 + P2 flag**)
└── v2597-c3vec    (kernel 20146f36… 354829 B / host b1388428… 23620 B / **c3 整行向量写回**)
        ↘              ↙
        v2605-us4-break5  (kernel 5d1c92d6… 347543 B / host f5eadc1c… 29929 B)
```

| 文件 | 字节 | md5 |
|---|---|---|
| `op_kernel/radius.cpp` | **347 543** | `5d1c92d6ae797145a3d680a2938dc7c0` |
| `op_host/radius.cpp` | **29 929** | `f5eadc1cf0b44f1753b6156024162f2f` |
| `op_kernel/radius_tiling.h` | **3 447** | `28ddfd862c53c09e7c8a28b2a1169fdf`（= `v2596` 版，含 `thinRec[64]`） |
| `op_kernel/tiling_key_radius.h` | **3 430** | `afada4ae46bf3485043760dd0bd40bde`（= 父包逐字节不变） |
| **合计** | **384 349** | `< 386 000`，余 **1 651 B** |

- `CRLF = 0` / 裸 `CR = 0` / 无 BOM（四文件）。
- 二进制等价的**唯一**差异源（逐 hunk 审过，脚本见 §9）：`v2605 vs v2596` = 17 个 `c3vec` 代码 hunk；
  `v2605 vs v2597` = P1（表替换 120 行逐核入口推导）＋ P2（一道 `PIPE_ALL` → `S_V` flag）＋ 1 行 `w3` 合并。
- host 29 929 B 与 `v2596` 的 30 219 B 只差**注释**（同一份代码，字节预算整形时删了 27 行超长整行注释，
  原文归档在 `build/v2605/trimmed_comments.txt`，可回滚）。

---

## 2. 唯一变量（逐条到文件与行）

本包 **不是** 一个"新机制"，它是**两个已各自通过门禁的机制的正交合并**。之所以必须合并成一件（而不是两炮），
因为两者改的是**同一个 kernel 的两处不相交区域**、且都在 µs4 四格的主路径上：分开发等于把同一个入口的
GM 取数税各付一次。

### 2.1 机制 A（继承 `v2596`，本包对四格的**唯一**期望来源）—— 入口预判表 P1

| 位置 | 内容 |
|---|---|
| `op_kernel/radius_tiling.h` | `RadiusTilingData` 从 48 B 扩到 **568 B**：`thinMetaLo`(48)/`thinMetaHi`(52) 元字 ＋ `thinRec[64]`(56) 逐核 8 B 记录 |
| `op_host/radius.cpp` L271 | `for (i<64) tiling->thinRec[i] = (3ULL<<48);`（默认"厚路径"） |
| `op_host/radius.cpp` L262–L349 | 只有 `SMALL_US == 1`（= µs 四格）才出表；每核一条：`bit0..15 = q0`、`bit16..31 = q1`、`bit32..47 = ze=m·k`、`bit48..49 = code`；`metaLo` 装 `n/k/bn/ignSame/DD/maxRej` 等 |
| `op_kernel/radius.cpp` **L6085** | `RadiusLoadTilingU64()`：对齐自适应取 8 B（8 B 对齐走一次 `int64` 读，否则两次 `uint32`） |
| 同上 L6103 | 三条 `static_assert`：`sizeof==568` / `thinMetaLo@48` / `thinRec@56`（槽位漂移编译期即炸） |
| 同上 **L6131–L6145** | 一次 8 B 元字读 ＋ 一次 8 B 逐核记录读，替掉原来 **6~8 次 GM 标量读 + 120 行逐核推导** |
| 同上 **L6146 / L6149** | `code==0` ⇒ `return`（本核零槽，等价于 `Process` 的 `q0>=q1`）；`code==1` ⇒ 直接装配 `RadiusCoreArgs` 进 `RadiusSmallDirect(..., entryFull=true)` |
| 同上 L6153–L6186 | 逐字段还原（k/n/q0/q1/r2/ignSame/DD/ze），`w3` 用 `tOn ? tg8[3] : tMeta` 复用元字（省一次 GM 读） |

**要点**：表说 `code=1` 时**仍要过 `RadiusSmallDirect` 自己的入口闸**；表说不能跑（`code=3`）就**根本不去试**
（这一步是 c2 的全部收益：c2 的 `bx=2` 让 `!seg` 为假，旧代码每次都白试一次再落回厚路径）。

### 2.2 机制 B（继承 `v2596`）—— 一道 `PIPE_ALL` 换成精确 `S_V` flag（P2）

`op_kernel/radius.cpp` L2659–L2660：`PipeBarrier<PIPE_ALL>()` ⇒ `SetFlag/WaitFlag<HardEvent::S_V>(0)`。
判题机单价：一道屏障 ≈ **1.04 cycle**，**每核一次**，四格 × 40 核 ⇒ 量级 ≈ 0.001 µs，**纯止损**。

### 2.3 机制 C（继承 `v2597`）—— c3 命中行「整行向量写回」

`op_kernel/radius.cpp`：L895 `enum{VCAP=512}`、L968 hoisted `st`、L1024 `vecOK`、L1041 `vecUBw`、
L1197–L1232 整行装配（`GatherMask` → `V_S` → `Duplicate`/`Adds` → `Cast` int32→int64）、
L1323–L1326 `V_MTE3` flush、L821–L851 `FPGATE_LAND` shim 前移到 `RadiusGridScan` 之前（顺序依赖）。

> **⚠️ 对 µs4 四格它的期望值是 0，而且是被源码结构决定的**：`vecOK` 要求
> `DD == 2 && (kk >= 64) && ((kk & 7) == 0) && !ignSame`。
> 而四格的 K 分别是 c1/c7 **K=32**、c2 **K=4**、c8 **K=8**（`K<64` 是这四格的定义性特征，AGENTS §0.3 ③）
> ⇒ **四格一个都进不了这个分支**。`build/v2597_probe.py` 实测也印证：c3 形态 `gate=346 / ubrow=346`（bn=40），
> 而 c1/c2/c7/c8 形态 `gate=0`。
> **所以本包合并 C 不是为了四格，而是为了不把现役最强包（`v2597`）在 c3 上的收益丢掉。**

---

## 3. 为什么不是已闭方向

| 已闭线（AGENTS §0.5） | 本包为什么不是它 |
|---|---|
| ~~① 造表向量化 4/4 RE~~ | 本包**不造 `ix` 表**、不在 AICore 里做任何 `int↔float` `Cast`/`Muls`/`ArithProgression`。表是 **host 上的 C 循环**，kernel 只读 8 B。 |
| ~~② 启动/入口：`p00entry` 热态零收益 / 单枚举编译 −0.70 分~~ | 本包**不换枚举、不改 `KERNEL_TYPE`、不动 `blockDim`**（见 §7 的闭线表）。P1 减的是**每核 6~8 次 GM 标量读（≈73 cycle/次）与 120 行推导**，不是"入口符号大小"。 |
| ~~③ 屏障：换原语 0.08 µs~~ | P2 正是"**减数量**"那一类里唯一还有理论余量的一条（每核 1 道 ⇒ 1.04 cycle），且它只在本包顺带捎上；期望值 ≈0.001 µs，**不构成发炮理由**。 |
| ~~④ 写端：`v372` burst sink 本身 / 空槽预填 / 只换一种 `DataCopy`~~ | 机制 C 是 `v2597` 自己的形态（**命中行整行装配**，不是空槽预填、不是换批量 `DataCopy`），已在 c3 上落地；本包不改它的任何门。 |
| ~~⑤ `DataCopyPad` 基址非 32 B 对齐 / `Gather` 12 B 跨步 / `v380-notab` 无表跨步 DMA~~ | 本包新增的写端只走**已有**的 `DataCopyPad` 路径，唯一变量是"往 burst UB 缓冲里怎么装行"，且只在 c3 触发。 |
| §0.5 第 5 条：`v1031-netdel` 净删 677 B 仍 −4.5 分 | 本包**不靠"净删字节"挣钱**（真正减的是"每核串行操作数"）。字节整形（−3 869 B 注释）是**预算合规**动作，不当收益。 |

---

## 4. 预登记判据（发炮前写死，避免事后找理由）

**同一时刻**读 `tbest`，逐格比 µs（不比分数，AGENTS §2 第 3 条）：

| 格 | `v2597-c3vec` 现役 | 本包预登记**通过线** | 预期落点 `[UNVERIFIED]` |
|---|---|---|---|
| c1 | 6.750 | `≤ 6.70` | 6.55 ~ 6.62 |
| c2 | 6.523 | `≤ 6.47` | 6.32 ~ 6.40 |
| c7 | 7.347 | `≤ 7.29` | 7.15 ~ 7.22 |
| c8 | 7.043 | `≤ 6.99` | 6.84 ~ 6.91 |
| c3 | v2597 已含 c3vec | 不许比 `v2597` 差（本包逐字节相同） | 持平 |
| c4/c5/c6 | — | **任一格变慢 > 1% 即判负**（§5 第 5 条：加代码会惩罚没碰的 shape） | 持平 |

- **判负条件**：四格中任意一格 **慢于** 现役，或 c4/c5/c6 任一格 **> +1%** ⇒ 判定"合并无收益"，回滚到 `v2597`。
- **判正条件**：c1/c7/c8 各 **≥ 0.05 µs**、c2 **≥ 0.4 µs**（c2 是窗口计，±0.18 µs 噪声，AGENTS §0.6）。
- 判据里**不写"5.0 µs"**：本包在数学上到不了（§7）。

---

## 5. 本地门禁读数（全部在 `D:\cann_gcc_2026_mfg`、2026-12-06）

### 5.1 主门禁：`build/v2202_suite/run_suite.py` —— **34/34 PASS**

```
python -X utf8 -B build/v2202_suite/run_suite.py v2605-us4-break5
编译: OK  14.34 s     用例 34/34 PASS     RESULT: PASS
含 bn=40 / bn=20 / bn=1 三档拓扑；
c2 形态 c2-d2k8-f32-bx2by2 (b1/b20, wrap)、c8 形态 c8-d2k8-f16-by2 (b1, wrap+)、
c8-ign-d2k8-f16-by2、csr-c3-d2k64-f16(b40)、c4/c5/c6 全档 → 逐字节对 golden 全同。
排序链覆盖: Sort32>0 11 例 / MrgSort>0 11 例 / RadiusSortPoolG>0 11 例（合并没碰排序臂）
```

### 5.2 µs4 四格 × bn∈{40,20,12,8} 真机语义 sweep —— **16/16 PASS**

`build/v2605/bnsweep.py`（走 `RadiusRunRange` 真跑，不是模型）：

| 形态 | b40 | b20 | b12 | b8 |
|---|---|---|---|---|
| c1 `n2048 m75 D3 k32 f32 单批` | PASS | PASS | PASS | PASS |
| c2 `n2048 m40 D2 k4 f32 bx2 by2` | PASS | PASS | PASS | PASS |
| c7 `n2048 m75 D3 k32 f16 单批` | PASS | PASS | PASS | PASS |
| c8 `n2048 m75 D2 k8 f16 bx1 by2` | PASS | PASS | PASS | PASS |

### 5.3 每核 `ok` 计数 ＋ `Σnq == m`（AGENTS §9 ⑳ 硬要求）—— **PASS**

`build/v2605/percore.py`（镜像模型；**为什么不能靠门禁**：`run_suite` 的 `extract_core()` 只抽
`[CORE-BEGIN]..[CORE-END]`，**`radius()` 入口（P1 就长在那儿）在 hostsim 里被整块预处理掉** ⇒ 34 例全绿对 P1 是**零覆盖**）：

| 格 | bn | thin | zero | thick | Σnq | m |
|---|---|---|---|---|---|---|
| c1 | 40 / 20 / 12 / 8 | **40 / 20 / 12 / 8** | 0 | 0 | 75 | 75 |
| c2 | 40 / 20 / 12 / 8 | 0 | 0 | **40 / 20 / 12 / 8** | 40 | 40 |
| c7 | 40 / 20 / 12 / 8 | **40 / 20 / 12 / 8** | 0 | 0 | 75 | 75 |
| c8 | 40 / 20 / 12 / 8 | **40 / 20 / 12 / 8** | 0 | 0 | 75 | 75 |

- 四格所有核的 `code ∈ {0,1,3}`；**全部核 `Σnq == m`**（不丢行、不重行）；
- `code==1` 的核，其 `(q0,q1)` 与父包入口推导**逐位相同**（脚本内逐核断言 `pa[1]==ka[1] ∧ pa[2]==ka[2]`）；
- **c2 全部 `code=3`**（= 一次都不白试 `RadiusSmallDirect`，这正是 c2 的收益来源，符合 `v2323` 的 `segA=false` 结论）。

### 5.4 等价性穷举：`build/v2605/verify_us4.py` —— **PASS**

```
比较点 1 181 952 个；本包动作分布 {'RUN': 53274, 'THICK': 509640, 'ZERO': 28062}
保守回退（父包能 RUN、本包走厚）× 0          Σnq == m：OK
A 列编译: OK    B 列编译: OK (向量列)        RESULT: PASS
grid: n∈{63..2049} × m∈{1,2,20,28,75,128,511,512} × k∈{1..128} × D∈{2,3}
      × bn∈{1,8,12,14,19,20,40,48} × 对齐 3 态 × (bx,by)∈{(1,1),(2,1),(1,3),(2,2)}
```

### 5.5 机制 C 真跑证明：`build/v2597_probe.py v2605-us4-break5` —— **PASS**

```
c3-d2k64-f16      b40  gate=46    ubrow=0    ubchunk=33
c3like-n8k-dense  b40  gate=346   ubrow=346  ubchunk=40   ← 整行向量写真跑
c3like-n16k-dense b40  gate=346   ubrow=346  ubchunk=40
csr-c3-d2k64-f16  b40  gate=0     ubrow=0                ← 与 v2597 同点同值（合并未走样）
整行向量写累计 692 行；差异用例 0；RESULT: PASS
```
（c1/c2/c7/c8 形态在本探针里 `gate=0` —— 与 §2.3 的结构性结论一致。）

### 5.6 静态红线

```
op_kernel/radius.cpp            347543  CRLF=0  CR=0  BOM=False
op_host/radius.cpp               29929  CRLF=0  CR=0  BOM=False
op_kernel/radius_tiling.h         3447  CRLF=0  CR=0  BOM=False
op_kernel/tiling_key_radius.h     3430  CRLF=0  CR=0  BOM=False
TOTAL=384349 (<386000: True)
PRINTF/getenv/getenv_s: 0 处        Duplicate<int64_t>: 0 处
(float)(uint…) / (float)(unsigned…): 0 处   ← AICore 禁的那条
host L368: currentWorkspace[0] = 0;
kernel L6103: static_assert(sizeof(RadiusTilingData) == 568u, …)
```
`(uint32_t)(x)` 型整数强转 12 处**全是整数到整数**（`v2596`/`v2597` 同位置，两包都已判题 8/8 Pass），逐条核过。

### 5.7 `check_scope.py --check` ⇒ **FAIL**，但**与本包无关**

```
[FAIL] 分支变了：overnight/radius-overnight-1121 -> main      ← 会话开始前就已是 main
[FAIL] 受控文件被修改：2_roxy/TRANSCRIPT.md
[FAIL] 受控文件被修改：AGENTS.md
[FAIL] 受控文件被修改：README.md
[FAIL] 受控文件被删除：build/__pycache__/*.pyc（十余个）
[WARN] HEAD 变化：4295e9e224 -> cc2792ecab（这些路径不参与 md5/sweep 校验）
[WARN] 新包缺 NOTES.md：ops/radius/v2605-us4-break5/   ← 本文件补上后该条消失
[INFO] 新增 build/*、build/v2605/*（允许区）
[FAIL] 里含 `ops/radius` 的有：0 条
```
⇒ 该 FAIL **全部是会话开始前就存在的仓库状态**（分支已切到 `main`、AGENTS/README/2_roxy 被改、pycache 被删），
**与本包无关**；本包相关的那条 WARN（缺 `NOTES.md`）已由本文件消除。
本包的所有写操作只落在 `ops/radius/v2605-us4-break5/**` 与 `build/v2605/**`；**没有触碰任何既有 `ops/radius/v*`、
`data/`、`tools/`、`docs/`、`refs/`**。AGENTS.md 的 `M` 状态在本会话开始前就存在。

---

## 6. 本地**不能**做的那件事（写清楚，别让下游误读）

- 本机 `npu-smi` 不存在 ⇒ **没有 NPU**。所有 µs 数字都是**判题机口径的模型账**，一律 `[UNVERIFIED]`。
- `run_suite` / `bnsweep` / `verify_us4` 只能证**语义**，不能证**时间**（`_devlab.py ping` 恒坏）。
- **`build/us4fast/verify_us4.py` 的 §9.4 已声明**：`v2596` 的 devlab 侧 A/B 不可判（噪声是效应的 20~70 倍，
  绝对读数 14~30 µs vs 判题 6.7~7.2 µs）。本包继承同一口径——**没有判题读数就不许写"更快"**。

---

## 7. 为什么"5.0 µs"在本血统里到不了（这条写给决策者，不是写给内核）

### 7.1 分解模型（对现役四格复算，残差 ≤ 0.08 µs）

`t = t0(B) + prep + body`，判题机标定：`t0(1)=3.547`、`t0(20)=5.090`、`t0(40)=12.357` ⇒ **每块 ≈ 0.363 µs**
（插值 `t0(8)≈4.12`、`t0(12)=4.44`、`t0(19)=5.01`、`t0(20)=5.090`）；`prep ≈ 1.381 µs/核`（`v940` 口径 `pfl=0`）。

| 格 | B（实际 `blockDim`） | t0 | prep | body | 模型 | 判题实测 |
|---|---|---|---|---|---|---|
| c1 | 12 | 4.44 | 1.38 | 0.93 | **6.75** | 6.750 ✓ |
| c2 | 20（`m=40`⇒`cap=20`, `nq=2`） | 5.09 | 1.38 | 0.05 | **6.52** | 6.523 ✓ |
| c7 | 12 | 4.44 | 1.38 | 1.53 | **7.35** | 7.347 ✓ |
| c8 | ≈19（`nq=4`） | 5.01 | 1.38 | 0.65 | **7.04** | 7.043 ✓ |

⇒ **`t0` 占 65~78%，`prep` 占 ≈20%，真正的"内核算术"只占 14~21%。**

### 7.2 结论：差距不在我们算得快不快，而在**发射贵**

- 四格 `tbest` = 5.047 / 4.367 / 5.150 / 4.390 µs，**全部 ≤ `t0(20) = 5.090`**
  ⇒ 榜首的 `t0` 必然 **≲ 4.1 µs**，而我们是 4.44~5.09。
- `t0` 是 **355 KB 单体二进制的属性**：死码汇率 **0.005 µs/KB** ⇒ 要把 `t0` 砍 1 µs 需要 **≈200 KB 死码**，
  本包全部预算只有 386 000 B。**这条路在本血统里算术上封死。**
- `prep ≈ 1.38 µs` 已被攻击过 ~10 次（`v624` / `v637` / `v2006` / `v2054` / `v2093` / `v2098` / `v2025` /
  `v2541` / `v2548` / `v2561`），其中 `ix` 造表 ≈0.798 µs 被 AGENTS §0.1/§22.9 判为**结构性**；
  `v380-notab`（无表跨步 DMA）慢 2.5~3.5×；`v640`（`CreateVecIndex`）RE。
- `body` 已到算术底：D=3 每 lane 8 条链、D=2 5 条链，FMA 被 `v2517` 全线禁（单次舍入改末位 ⇒ 必 WA）。

**⇒ P1 能吃的是 `prep` 里"每核 6~8 次 GM 标量读 × 73 cycle ≈ 440~580 cycle ≈ 0.24~0.32 µs"的一部分
（表把它压成 2 次读），扣掉 host 出表带来的 tiling 搬运增量，净期望 −0.13~−0.20 µs。**
这与"从 6.75 掉到 5.0（−26%）"差一个数量级，**必须明说，不许把 5.0 µs 写进任何预期**。

### 7.3 闭线表（本包**没有**再走一遍的坑，附读数）

| 坑 | 读数 | 出处 |
|---|---|---|
| 降 `blockDim` | `c1 6.853 → 8.407`；`v2557` 去掉 `bx<=1&&by<=1` 门后 **c8 +31%（7.160→9.380）** | `v2121` / `v2557` |
| `v2196-bcastsub` / `v2064 bd=8` | 10.5 µs / 无收益 | §0.5 |
| `SetScheduleMode` | **+5~12 µs** | `v2029` |
| `AIV_ONLY`（`v983-kt`） | c1 −0.01 / c7 +0.07 / c8 +0.09 µs，全在噪声内 | §0.5 第 2 条 |
| 单枚举编译（`v385-onekey`，`.o` −48.5%） | **−0.70 分** | §0.5 第 2 条 |
| FMA 融进 `d2` | 末位必 WA | `v2517` |
| fp16 打包 | 1e-3 判据贴边 | §0.2 |
| 非零 `workspace` | 固定 **≈1.1 ms** 罚（与大小几乎无关） | `v1691-wsprobe2` |

**"最优 `blockDim`"也已算过**：模型给 c1 的最优 `B≈15`（预测 6.72 vs `B=12` 实测 6.657）⇒ **无增益**；
且 `B` 是机身的因变量（`t=t0(B)+prep+⌈m/B⌉·机身`），机身一改就得重标定，不是独立旋钮。

---

## 8. 给下一棒的具体建议（若要继续往 5.0 µs 走）

1. **唯一还有量级余量的方向是 `t0`，而 `t0` 只对"二进制的发射形态"敏感**：要么把 kernel 拆成"µs4 专用小 TU"，
   要么走**另一套机身**（不同 `KERNEL_TASK_TYPE` 之外的机制：`v970-tplkt` 那条 `ASCENDC_TPL_KERNEL_TYPE_SEL(AIV_ONLY)`
   至今是唯一未被证伪的发射侧通道，官方文档 §4(f) 点名"纯 Vector 算子会被混合启动、白起 Cube 核"）。
   本包**没有**动它（不改枚举是本包的纪律），所以与本包**正交**，可以叠加。
2. `prep` 里只剩"点 DMA 解交错"未被结构性论证；`ix` 造表已封。
3. **不要再对四格发 `blockDim` / 屏障 / 写端的炮**（§7.3 已逐条有读数）。

---

## 9. 复现命令（全部只读 + 只写 `build/v2605/`）

```powershell
python -X utf8 -B build/v2202_suite/run_suite.py v2605-us4-break5     # 34/34 PASS
python -X utf8 -B build/v2605/verify_us4.py                          # 等价性穷举 PASS
python -X utf8 -B build/v2605/percore.py                             # 每核 ok / Σnq==m PASS
python -X utf8 -B build/v2605/bnsweep.py v2605-us4-break5            # 四格 × bn{40,20,12,8} PASS
python -X utf8 -B build/v2597_probe.py v2605-us4-break5              # 机制 C 真跑 PASS
python -X utf8 -B build/v2605/lint.py                                # 静态红线
python -B handoff/gpt/tools/check_scope.py --check                    # 见 §5.7
```

合并/整形的脚本也留在 `build/v2605/`：`merge_c3vec.py`（3 路合并，遇未登记代码 hunk 直接 FATAL）、
`diff3.py`/`diff4.py`（双向 hunk 审计）、`shrink.py`（字节预算整形，删除原文可回滚）、
`trimmed_comments.txt`（被删的 27 行注释原文）。

---

## 10. 未发

本包**未提交判题**（`sid: 未发`）。所有时间数字均为模型/外推，标 `[UNVERIFIED]`。
