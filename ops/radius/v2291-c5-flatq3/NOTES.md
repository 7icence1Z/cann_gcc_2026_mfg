# v2291-c5-flatq3 —— 路线 1 `FLAT-Q3`（c5 三维 fp16 常驻 + 核内细网格）

> 血统包：`ops/radius/v2285-c3-c6-combo`（md5 `a21eed8a55453ac887c274c32addc31c` / kernel 349 507 B）。
> 本包创建时 4 文件**逐字节相同**（仅新增本 NOTES）。
> **状态：未发炮。本机无 NPU / CANN，一切 µs 均 `[MODEL]`。**

## 0. 当前状态（2026-12-03 收口）

- ✅ `radius.cpp` 顶层 `RadiusGlobalCSR` 最前面加了形状门 + `RadiusFlatQ3`（见 §8.1），
  4 文件 CRLF=0 / BOM=0，`build/v2291_size.py` ⇒ kernel **345 581 B**、**4 文件 373 374 B**（上限 386 000 ⇒ 余 12 626 B）；
- ✅ `python -B build/v2202_suite/run_suite.py v2291-c5-flatq3` ⇒ **34/34 PASS**，
  `csr-c5-d3k64-f16` 行 = `sort32=0 mrg=0 calib=0 spOK=0 poolG=0 csr=40`；
- ✅ 新增压测 `python -B build/v2291_stress.py` ⇒ **8/8 PASS**（大 shape `n=61 440 / m=5 120` 0 diff、强制回退档 0 diff，见 §8.3）；
- ⚠️ 全部读数是本机 CPU 仿真（无 NPU / CANN）⇒ 一切 µs 仍 `[MODEL]`，**不许写成实测**。

## 1. 唯一变量（设计目标）

`DD==3 && FP16 && !a.seg && a.bn==40 && a.k==64 && a.n<=65536`（且 `q` 可常驻）时，
c5 走**核内常驻 + 核内细网格**，删掉：
`S1 全局 bbox`、`S2 双直方图`、`S3 40 行归约`、`S4 逐点 27 邻域散写`、`S5` 的 GM 池装填、
以及 **7 道 `SyncAll` 里的 6 道**（新臂 0 道）。

## 2. 三个已算死的数（依据 `build/c5_arch/C5_ROUTE_AB.md`）

| 量 | 值 | 来源 |
|---|---|---|
| 常驻点（核内框 + `±r` halo，`C=1728`、`cs=1.55r`） | **5 910**（35.6 点/格） | `n=61 440 ÷ 40` × 2.51× |
| 每查询候选 `al` | 508（`n≈32 500`）/ 962（`n=61 440`） | 闭账两档 |
| 预期 | **126 µs**（吃 L2 ⇒ 105）⇒ 均分 **+1.37** | 逐阶段 227 035 cycle |

## 3. 四个来自工具链复核的硬事实（决定实现形态）

### 3.1 UB 是**一整块连续 arena**，新臂可零布局改动
`RadiusCsrUB<DD>`（L3589）所有平面按常量偏移从同一 buffer 切出，`ubEnd = oSB + spcap*4 = 185 376`
（`static_assert(ubEnd <= 188*1024)`）。新臂不进 S1-S4 ⇒ **9 张格表 `[0, 9*ccap*4 = 62 496)` 全死**，
可直接当常驻点区：`5 910 × 10 B = 59 100 B ≤ 62 496 B` ✓ ⇒ **`ubEnd` 一动不动，零布局风险**。
`u.ppx/ppy/ppz/ppj`（`oPX..`）、`u.dd`、`u.tmp`、`u.msk`、`u.HT`、`u.htv`、`u.QC` 全部沿用。

### 3.2 「0 `Sort32/MrgSort`」在无排序模型下**反而是唯一可本地验证的形态**
`shim_sort.h` 实现了 Sort32/MrgSort 的语义（套件自检 PASS），但 `v2283` 的教训是本地对**新排序用法**无覆盖力。
本包**用一个排序都不用**（见 §3.3），因此 `sort32=0 / mrg=0` 是**自动证据**且语义可被 34 用例直接对拍。

### 3.3 池可以**不排序、不建格表**地造出来（本设计的核心简化）
对每个格，池 = 27 邻域内的常驻点 = 坐标空间一个轴对齐盒
`[lo + (q-1)·cs, lo + (q+2)·cs)`（三轴各一次，**与今天 27 格并集逐点等价**）。
⇒ 每格只需 **6 次 `CompareScalar` + 5 次 `And` + 1 次 `GatherMask`**（5 910 lane）≈ **437 cycle/格**
⇒ 43.2 格 = 18.9 k cycle = **10.5 µs**，比"排序 27 µs + 组装 7.8 µs"**便宜 2.5×**，且删掉了 `Sort32` 与格表。
（对比 §2 原账：126 µs 里"格排序 11 + 重排 15.6 + 池装填 7.8 = 34.4"，此处只要 10.5 ⇒ **再省 24 µs**，
预期收紧到 **≈102 µs ⇒ 均分 +2.15**。此为新账，需真机验。）

### 3.4 门禁的插桩口径（`build/v2202_suite/run_suite.py` L142-161）
`bn==40 && !seg` 时套件**直接起 40 线程并发调 `RadiusGlobalCSR(a, V2202Sync{&bar})`**，逐核累计
`csrok/csrno`，失败的核**事后**再走 `RadiusRunRange`。⇒
- 新臂写在 `RadiusGlobalCSR` 内部并 `return true` ⇒ **`csrok=40` 自动成为"40/40 核进臂"证据**；
- `Sort32/MrgSort` 计数由 shim 自记 ⇒ **不进新臂就自动 0**；
- **代价**：`INJ` 的 4 个锚点断言 `count==1`（L216），新代码**不许出现**这四段原文
  （`spNmax = RadiusSortCalib<DD>(...)`、`spOK = spCal && (al64 <= spNmax);`、
  `const bool qsArm = qsWant && spCal && (spLeg96 != 0);`、`RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8);`），
  否则套件直接 `SystemExit`。

## 4. 🔴 阻塞：8 700 B 预算 vs 新臂体量

| 项 | 字节 |
|---|---|
| 基包 4 文件 | 377 300 |
| 上限（`AGENTS §3③` / 本仓 `pre_submit` A 规则） | 386 000 |
| **可用** | **8 700** |

新臂最小体量（密写、注释全搬进本 NOTES）：形状门 8 行 + 点流/盒测/压实 45 行 + 查询常驻 15 行 +
逐格盒取池 25 行 + 距离链 30 行 + 命中排序/写回 40 行 + 溢出兜底 20 行 ≈ **180 行 ≈ 7.5-8.5 KB**
⇒ **刚好贴顶、没有任何余量**，且**无法与既有 `postS` 命中路径共存**（它内联在 `RadiusGlobalCSR` 里，抽不出来）。

三条出路（需 lead 决策）：
1. **密写 + 自带精简命中链**（不抽既有代码）：可行但零余量，且命中链要重写（j 序首 K + `(-1,-1)` 填充 + int64 落盘），**语义风险最高**；
2. **换基包 `v2265-c5-postS-ign`**（4 文件 371 KB ⇒ **15 KB 余量**）：代价是丢 `v2285` 的 c3/c6 增益
   （若 c3/c6 增益 < c5 的 +1.37，则划算，需 lead 给 c3/c6 那两格的实测 Δ）；
3. **允许删死码**：本臂让 c5 的 `RadiusSortPoolG/RadiusSort256/RadiusSortGP/RadiusSortCalib` 全部失效，
   但它们仍被 c4/c6 使用 ⇒ 不能删。**除非**把新臂扩到 `DD==3` 的 c1/c7（不划算）。

**我的建议：方案 1 先做一个"最小闭环"**，即先用 §3.3 的无排序池 + **复用 `postS` 的命中链逻辑（复制而非抽取）**，
并把 `ignSame` 支持先门控关闭（`!a.ignSame`），把 `csr-c5-d3k64-ign` 用例留给第二段；理由是
`ignSame` 只改"是否跳过 `j==i`"一行，但要在复制出来的命中链里正确插入，属于**第二个唯一变量**。

## 5. 回退与溢出（无死锁设计）

- **进门门是形状量**（`a.n/a.k/a.bn/DD/FP16/seg/ignSame`）⇒ 40 核**必然同进同出**，进门不死锁；
- **核内溢出**（`cntBox > cap` 或 `nqc > qcap`）⇒ **绝不 `return false`**（老路带 `SyncAll` ⇒ 单核回退必死锁），
  改为本核走**纯 UB 流式兜底**（逐查询从 GM 流式扫点，仍 `return true`）：
  `cntBox ≤ 6 249`（62 496 B ÷ 10 B）是常驻上限，超出只掉速不掉语义。

## 6. 预登记判据（发炮前填）

- 门禁：`run_suite.py v2291-c5-flatq3` **34/34 PASS**；`bn=40` 下 c5 两用例 `csrok=40`、`sort32=0`、`mrg=0`；
- 压力：`n=61 440, m=5 120, D=3, k=64, fp16` 逐字节 0 diff；
- 发炮（**禁止，本包未获准**）判据：c5 `Δ ≤ −40 µs`（199.3 → ≤159）；`−40 < Δ ≤ −15` 观察；`Δ > −15` 判负。

## 6.5 写回契约与代价模型的四个实测事实（读码所得，v2291 第二轮）

### (a) 输出是 **(i, j) 索引对，不含距离** —— 删掉最大的一项风险
`RadiusPut(o0, o1, s, vi, vj, ...)`（L181-186）逐字：`o0[s] = vi; o1[s] = vj;`，
调用处 `RadiusScanQuery` 传的是 `(i, t)`，且注释写明空槽写 `(i, -2)`。
⇒ `out` 是 **(2, m·k) 的 int64**：`row0` 恒等于查询号 `i`，`row1` 是命中的**点号** `j`，空槽 `-1`。
⇒ **不需要任何 float→int64 转换**（此前担心的 `Cast<>` 数值语义问题、`Duplicate<int64_t>` 禁用问题全部消失）；
`row0` 可整行 `Duplicate(i)`+`Cast` 后一次 `DataCopyPad`，`row1` 只需在 `-1` 底板上标量写 ≤ k 个 `j`。

### (b) 常驻区按 `j` 升序构建 ⇒ **命中列表天然是扫描序 ⇒ 一次排序都不需要**
点流按 `j` 升序进入常驻区，`GatherMask` 保序 ⇒ 压实出的命中序列就是题目要求的
"first-K by scan order"。`postS` 的逐查询 Shell sort（L5177）、`QS256`（L5274）、
`RadiusSortPoolG` 存在的**唯一理由就是恢复 `j` 序**，而本设计从构造上就有 `j` 序。
⇒ 额外删掉 5.3 µs，且**彻底消除"排序稳定性"这一类 WA 风险**（比两条路线原设计都更干净）。

### (c) 池**必须**保留：扫整个常驻区是 293 µs
每查询扫 `R = 5 910` 常驻点 ⇒ 128 × 5 910 = 756 k pair × 0.7 c = **529 k cycle = 293 µs**（死）。
⇒ 27 邻域盒取池是**结构性必需**，不是优化。

### (d) 修正我自己 §3.3 的"102 µs"：真实落点是 **116 ~ 137 µs**
§3.3 把"省 24 µs"算错了方向——那 24 µs 是**路线 1 自己的新开销**，不是从今天的 199 里扣的。
按今天的账重算（`al` 不变，因为池仍是 27 邻域并集）：

| 项 | 现状 | 本设计 |
|---|---|---|
| S2 + S4 + S3 + S5 池装填 | 25.2 + 37.9 + 8.3 + 42 = **113.4** | **0** |
| 点流（360 KB/核） | 0 | **+33**（吃 L2 ⇒ +12） |
| 池生成（盒取，43.2 格 × ~620 c） | 0 | **+15** |
| 命中排序 | 5.3 | **0** |
| 距离扫描 | 50 | 50（同为 27 邻域） |
| `t0` + S1 + S6 + sync | 12.4 + 2 + 15.3 + 3.5 | 12.4 + 0（本地）+ 20 + 0 |

⇒ **≈137 µs**（吃 L2 ⇒ **≈116 µs**）⇒ 均分 **+1.2 ~ +1.8**，不是 +2.15。
`al` 仍是第一未知量：若 `al = 962`，扫描变 89 µs ⇒ 落点 176 / 155 µs ⇒ +0.4 ~ +0.7。

### (e) 剩余工作量（按依赖排序，估计 170-200 行）
1. **形状门**（纯形状量，40 核同进同出）—— 8 行；
2. **点流 + 盒测 + 压实**（`RadiusCsrLoadPts<3,true>` 已给 `half` 面解交错写法，L3866-3896）—— 45 行；
3. **查询预载**（128 × 3 float）—— 唯一还没找到现成 helper 的一步：S5 里是内联的，
   需照 `RadiusCsrLoadPts` 的 MTE2+解交错写法自己写一段（不要标量逐条读，128×3×73 c = 15.5 µs 太贵）—— 20 行；
4. **逐格盒取池**（6 `CompareScalar` + 5 `And` + 4 `GatherMask`）—— 30 行；
   ⚠️ 按 lead 的提醒：**`CompareScalar` 的 `half` 重载本仓无真机先例** ⇒ 先 `Cast` 成 float 再比
   （或 `Maxs/Mins` 盒测），`And` 合并用 `int64_t` 字与；
5. **距离链 + 命中压实** —— 30 行；
6. **写回**（`row0` 一次 `DataCopyPad`、`row1` `-1` 底板 + 标量标 `j`）—— 35 行；
7. **溢出兜底**（`cntBox > 6249` ⇒ 本核逐查询 GM 流式，仍 `return true`）—— 20 行。

## 6.6 实现所需的 API 逐字形态（本轮从源码核出，下一轮直接抄，别重读）

### (1) 点装载 `RadiusCsrLoadPts<DD,FP16>(rawF32, halfT, base, st, len)`（L3866-3895）
逐字行为：`DataCopy(hlf, gm[st*DD], bulk*DD)` 连续拷 `bulk*DD` 个 half（`bulk = len & ~15`）⇒
`Cast(rawp, hlf, CAST_NONE, bulk*DD)` ⇒ **`raw` 是 AoS 布局 `raw[t*DD + d]`，不提供 SoA 解交错**；
尾部 `len-bulk` 个点走标量 `RadiusLoadPoint` + `SetValue`。
内部已自带 `SetFlag/WaitFlag<HardEvent::MTE2_V>(0)`、`PipeBarrier<PIPE_V>()`，尾部 `PipeBarrier<PIPE_ALL>()`。
⇒ **AoS→三平面必须自己再走一次 `Gather`（步长 `DD`）**，或用 `u.rmp` 那条"解交错字节坡道"（`u.rmp[i]=8i`，L4848）。
⚠️ 结论：`R3` 这类缓冲按 `len*DD` float 算容量（`DD=3`、`len=512` ⇒ 1 536 float = 6 KB）。

### (2) 掩码生成与合并
- `CompareScalar(dst, src, scalar, CMPMODE::LE, len)` —— **只对 float 用**（`half` 重载本仓无真机先例，
  按 lead 要求先 `Cast` 到 float）；
- `And(dst, a, b, len)` 合并；大小 = `len/8` 字节，`len=512` ⇒ 64 B；
- 掩码 **LSB-first**（`v653-bitscan` 判题机已证，`AGENTS §0.7 第 4 条`）。

### (3) `GatherMask` 两种既有形态（本仓至少 30 处调用）
```cpp
// A. 要压实计数（本轮要用这个）
GatherMask(dstI32, srcI32, maskU32, true, (uint32_t)len, {1, 1, 0, 0}, rsvd);
// B. 不要计数
GatherMask(dstI32, srcI32, maskU32, true, (uint32_t)nvu, ...);
```
逐字先例：L1600、L3302、L3350、L5231（`u.ppj` 压实）、L5170。
`dst`/`src` 都要 `.template ReinterpretCast<int32_t>()`，`mask` 要 `.template ReinterpretCast<uint32_t>()`。

### (4) 写回加宽（真机已验证的唯一通道，`AGENTS §0.8 第 1 条` / `v809` 8/8 Pass）
`Duplicate<int64_t>` **不可用** ⇒ `Duplicate(dstI32, -1, n)` + `Cast(dstI64, dstI32, CAST_NONE, n)`
+ `DataCopyPad(gmI64, dstI64, {1, (uint32_t)(n*8), 0, 0})`。
`out` 是 **(2, m·k) int64**：`o0[s]=i`、`o1[s]=j`（`RadiusPut` L181-186），空槽 `-1`。

## 7. 未验清单

1. `CompareScalar`+`And` 链在 5 910 lane 上的真机价（模型 437 cycle/格 未测）；
2. 40 核同读 360 KB 的 L2 行为（决定 126 vs 105 µs）；
3. `GatherMask` 在大 mask 上的 `rsvdCnt` 语义（已验证 API，但 5 910 lane 规模未跑过）；
4. fp16 常驻后的 `Cast<half→float>` 逐点价；
5. 未知：判题 `n`（61 440 vs 32 500）与 `al`（508 vs 962），两者决定 `al` 与池宽。

## 8. 实现记录（2026-12-03，`RadiusFlatQ3`）

### 8.1 落点与门

`op_kernel/radius.cpp` 顶层 `RadiusGlobalCSR<DD,FP16>` **最前面**（第一行就是门，早于 `a.seg` 的旧筛）：

```cpp
if ((DD == 3) && FP16 && !a.seg && !a.ignSame && a.bn == 40 && a.k == 64 && a.n <= 65536) {
    if (RadiusFlatQ3(a)) { return true; }
}
```

`RadiusFlatQ3` 自带 3 个内部件：`RadiusFq3In`（轴对齐盒掩码）、`RadiusFq3Sc`（`d2` 扫描 + 压实 + 追加行）、
`RadiusFlatQ3` 本体（bbox 折叠 → 40 slab 分区 → 常驻装填 → 逐批查询 → `int64` 行写回）。
**0 道 `SyncAll`**；容量溢出**不 `return false`**（老路会在 `SyncAll` 上死锁），改走**每核纯 UB 流式回退**后
`return true`；只有"40 核结论相同"的退化条件（`n<=0||m<=0`、`sp` 非有限/非正）才 `return false`。

### 8.2 三个真 bug（都已修，且都能被 §8.3 的用例复现）

1. **bbox 哨兵上溢**：用 `Duplicate(±3.402823466e38f)` 初始化 `mx/mn`，第一次更新 `x - mx` 直接溢出成 ±3.4e38
   ⇒ `mx` 归零、`mn` 归零 ⇒ 首个 64 lane 丢失、单边数据被钳到 0 ⇒ `xlo` 从真值 −200 变成 −87.5
   ⇒ 低 `x` slab 起点过高 ⇒ **部分查询无人认领、行没写**（套件表现为 `DIFF 43520 tok`、`got(424242,424242)` 驱动哨兵）。
   修法：**首块用实数初始化**（`Adds(mx, xf, 0.0f)` / `Muls(mn, xf, -1.0f)`），删掉两个哨兵。
2. **`WholeReduceMax` 是 max**：拿它归约"逐 lane 最小值"得到的是 `max_i(min_lane_i) ≥ 真全局最小`
   ⇒ `xlo` 偏高（实测 −96，真值 −200）⇒ 同上"低端查询没人写"。
   修法：**跟踪 `-x`**（`Muls(mn,xf,-1)` 起、循环内 `Add/Mins/Sub`），归约后 `xlo = -t2.GetValue(128)`；
   另把下界改成 `xlo - 1.0f`（`sp = (xhi-xlo+2)*0.025`）作**安全余量**，使 slab 0 的起点必 ≤ 真最小查询。
3. **流式回退踩了查询暂存**：回退把点块搬进 `raw`，而 `raw` 正是同批查询的暂存 ⇒ 同批下一条查询的 `qv`
   读到的是点坐标 ⇒ 回退档整行错（`got(0,0) vs gold(0,135)`）。修法：点块搬到 **`t2`（`u.tmp`，`RadiusFq3Sc` 不用它）**
   并同步把 `Gather` 源改成 `t2` —— **零字节**，且 `raw` 全程只装查询。

### 8.3 覆盖硬约束：`m >= bn`

slab 是按 `bid` 切的，**每个 slab 必须有一个活核**才有人写那批查询。真机 `blockDim = min(AIV核数, m)`
⇒ `m < 40` 时 `a.bn < 40` ⇒ 门不成立 ⇒ 自动回老路（自洽，无需额外判断）。
⚠️ 本机驱动**固定起 40 线程**（`bn=40` 传给 40 个 `RadiusGlobalCSR`），所以 `m < 40` 的手造用例会**假暴露**
"落空 slab 的行没人写"⇒ 压测里所有边界用例都把 `m` 提到 ≥ 64，并在脚本里注明原因。

### 8.4 验证矩阵（全部本机 CPU 仿真）

| 用例 | 内容 | 结果 |
|---|---|---|
| `run_suite.py` 34 例 | 全套语义对拍 | **34/34 PASS**，c5-f16 行 `sort32=0 mrg=0 calib=0 spOK=0 poolG=0 csr=40` |
| `suite-c5-d3k64-f16` | 判题形状原样（`n=4096,m=1280,k=64,f16`） | 0 diff，**40/40 核进新臂**（`nRes 154..251`），`Σnq=1288 ≥ m` |
| `stress-n61440-m5120` | `n=61 440, m=5 120, k=64, D=3, fp16, r=13` | **0 diff**，`nRes 3444..5683 < 6000`，回退 **0** 次，`Σnq=5151 ≥ m` |
| `bnd-dist` | `d2==0`、`d2==r²`（恰在判据上）、`d2=64.25/64.5`（恰在外） | 0 diff |
| `bnd-slab` | 查询 `x` 贴在 `slo_4`/`xhi` 上（`sp=0.25` 的 1e-8 级贴合）、命中点跨 slab 盒上界 | 0 diff |
| `bnd-extremes` | 查询取 **全局最小/最大 x**（回归 §8.2 第 1、2 条），命中点恰在 `±r` 且贴盒边界 | 0 diff |
| `bnd-tail-n4097-m513` | `n`、`m` 双尾块（`4097 = 8×512+1`、`513 = 512+1`） | 0 diff |
| `bnd-fullk-dense` | 命中数 ≫ K ⇒ 满 K 截断 + 查询批边界（`m=1280`） | 0 diff |
| `fb-overflow` | `n=61 440, r=60` ⇒ 常驻必然溢出 ⇒ **强制走流式回退** | 0 diff，回退 **40/40** 核各一次 |

`Σnq > m` 是**合法的**：查询恰落在 slab 边界时会被两个核各写一遍，两行逐字节相同（幂等）。

### 8.5 诚实说明

- fp16 常驻只对 **fp16 可表示**的坐标逐位无损（本门 `FP16` ⇒ 输入本来就是 fp16，判题也是 fp16 判据）；
  fp32 形状根本不进这条门。
- 距离判据在 **float 域**算、`d2 <= r2`（与 golden 同一条 `<=`），`CompareScalar` 只吃 float（先 `Cast`）。
- 常驻 6 000 点的 `6000` 是"值区容量"，判题 c5 形状只用 154~251、大 shape 用 3444~5683 ⇒ 回退档是**可达但非常驻**路径。

## 8.6 真机 32 B 写粒度 / V→V RAW 硬化（2026-12-03 复审后）

CPU shim 既不查 32 B 落盘粒度、也不查 V→V 冒险 ⇒ 以下三条只有真机才炸，**本地全绿是零信息**。

| # | 隐患 | 处置 |
|---|---|---|
| 1 | `rh[RES*k+nRes]`（`half`，32 B = 16）、`rj[nRes]`（`int32`，32 B = 8）随 `got` 递增 ⇒ 基址不对齐 | 步进改 `gt = (got+15) & ~15`：尾部 `[got,gt)` 用**永不命中的哨兵点**（`x = xlo-rc-16`，越界则改用 `xhi+rc+16`，两者都出界 ⇒ `fall=1` 走流式）填 `src3[0..2]` 与 `jh = -1`；`Cast`/`Adds` 计数用 `gt`、`nRes += gt` ⇒ **`nRes` 恒 16 对齐** |
| 2 | `Adds(row[cnt], jh, 0, nd)`，`cnt` 任意 ⇒ 行内追加基址不对齐 | `(cnt & 7) == 0` 时向量写 `np = (nd+7) & ~7` 并把 `[cnt+nd, cnt+np)` 标量补 `-1`；否则**整段标量搬** |
| 3 | `Duplicate(row[64+cnt], -1, 64-cnt)` 基址不对齐 | 先 `Duplicate(row[64], -1, 64)` 整块，再 `Duplicate(row[64], qi, cnt8)`（`cnt8 = (cnt+7) & ~7`），`[cnt, cnt8)` 标量补 `-1` |
| 4 | 相邻 UB 向量写→读缺 `PIPE_V` | `RadiusFq3In` / `RadiusFq3Sc` / bbox 折叠 / 行写回全部补（写→标量读一律 `PIPE_ALL`） |

**连带后果（不是新增变量，是 ① 的必然代价）**：哨兵占位使常驻多出 `≤15/块 × n/PB` 个槽位
（`n=61 440` ⇒ 约 900 槽）。原 `RES = 6000` 会因此把 `n=61 440` 的顶层 slab 顶出容量 ⇒ 全核回退。
处置：`RES 6000 → 6912`，并把 `rj` 从 `[36 000, …)` 挪到**真正空闲**的 `oSA`（`spA+spB` = 27 648 B，
本臂不用排序表）、`ql` 挪到死亡格区尾部 `41 472`（2 048 B）⇒ `rh` 3×6912×2 = 41 472 B，
`rj` 6 912×4 = 27 648 B，末地址 = `ubEnd = 185 376` **一位不多**。
⚠️ 踩过的坑：`ql` 一度放在 `row32+512`，与 `GatherMask(ql, row, …)` 的**源重叠** ⇒ 只有 `t ≥ 128` 的查询下标被写坏（`q128..` 整行未写）。

**压测新增断言**（`build/v2291_stress.py`，跑在插桩 TU 上）：每核 `nRes % 16 == 0`、
每条向量分支 `cnt % 8 == 0 && np % 8 == 0`、判题形状 `sca == 0`（证明对齐分支真的被走）、
回退档 `vec > 0 && sca > 0`（两条分支都真跑）。
