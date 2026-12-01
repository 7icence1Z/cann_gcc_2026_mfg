# v2023-csr-turbo —— `RadiusGlobalCSR` 四条标量 / 屏障大洞的向量化

> **状态：未发（本包未提交判题机，包内 sid 一律写"未发"）。**
> 本文所有时间/收益数字都是 `[UNVERIFIED]`，写法遵守 AGENTS §远程交接硬性规则第 1 条：
> **预期值 + 依据 + 反证条件**。本地六道门只证**语义**，不证性能。

---

## 0. 一句话

`v2020-csr-fast` 的 40 核全局 CSR 臂已经用真机把 **c4 = 449.559 µs / c5 = 202.451 µs** 刷成全仓历史最佳
（c5 相对旧最佳 213.687 µs 是 −11.2 µs，官方口径 3.00× tbest），但臂内还留着**四条纯标量 / 纯屏障**的开销。
本包**只**把这四条换成向量 + DMA：阶段 5/6 的整行写回、阶段 5 的逐格铺池、阶段 3 的逐行读直方图。
**输出与 v2020 逐字节相同**，`SyncAll` 仍是 7 道，`workspace` 仍是 0。

---

## 1. 血统与唯一变量

| 项 | 值 |
|---|---|
| 基线（整目录 `Copy-Item -Recurse` 复制） | `ops/radius/v2020-csr-fast/` |
| 基线 `op_kernel/radius.cpp` md5 | `89189ae74ccc638496ef249780024228`（343 806 B） |
| 基线 `op_host/radius.cpp` md5 | `c281f275527b9b83538cd82513bfc720`（13 440 B） |
| **本包** `op_kernel/radius.cpp` md5 | `10810f7e9337b121f987d7c9fa37bdd0`（351 543 B） |
| **本包** `op_host/radius.cpp` md5 | `c281f275527b9b83538cd82513bfc720`（**与基线逐字节相同**） |
| `radius_tiling.h` / `tiling_key_radius.h` | 均与基线逐字节相同（1 562 B / 1 146 B） |
| 基线自身的血统 | `v2019-c2logn-us4clean`（md5 `5cbd35c20aa2f9057be445389ac5b1a0`）+ `v2013-global-csr`（md5 `f67841de34a05ff87d9abcb0f5d19125`）的机制 |

**唯一变量 = `RadiusGlobalCSR` 一个函数体内的四段代码。**
用 `difflib.SequenceMatcher`（`autojunk=False`）对全文件做逐行比对：**36 个 hunk，全部落在
`v2020 L4246–4791` ↔ `v2023 L4246–4883` 这一段区间内**（= `RadiusGlobalCSR` 的头注释 + 函数体）。
这 36 个 hunk 之外，5 372 行里**一个字节都没动** —— 包括 `RadiusUbDirect`、`RadiusSmallDirect`、
`RadiusQueryCells`、`RadiusGridScan`、`Process()` 的路由顺序、以及全部 4 个模板特化锚。

**为什么不是已封方向**（AGENTS §9 ⑰ 的闭线清单逐条对照）：

- 不是"造表向量化"（§0.5 第 1 条）：本包**不碰**任何下标表 / `ArithProgression` / `CreateVecIndex`。
- 不是"blockDim / 启动 / 流水深度 / flush"（§0.5 第 2、3 条）：`blockDim`、`t0(B)`、屏障**种类**全不动。
- 不是"写端攒批 burst sink"（§0.5 第 4 条）：那条讲的是「命中先攒进 UB、再按输出行分段落盘」这个**结构**
  （`v372` 起 8/8 在跑）。本包改的是**同一结构内**每一行的落盘**指令形态**：
  从「kk 次标量 GM 存」改成「1 次 `DataCopyPad`」，写域、写序、值域完全不变。
  §0.5 第 4 条点名关闭的是 `v604-msbulk` / `v606-kk512` / `v608` 那三种「收窄窗口 / 靠空槽比例 / 只换批量 `DataCopy`」，
  本包都不属于：本包是**把标量改成向量**，不是换个批量大小。
- 不是"空槽预填"（`v649-outprefill` / `v650-coldprefill`，§0.7 第 3 条）：那两条是**加**一段预填/铺底逻辑，
  实测全负。本包的 `-1` 填充来自 `Duplicate`，它是**替换**原本已经存在的 `kk-cnt` 次标量 `-1` 存，
  总工作量只减不增（见 §2.2 的逐 op 对照）。
- 不是 `v838`（§0.7 第 9 条 (d)：`D1+D2` = 预填 `-1` + 常量长度 `DataCopyPad`，判负 +8.4 µs）：
  `v838` 判负的原因是"行缓冲里要按序装 `(i, id)` **对**，就得付逐命中向量化取出的 6 条 op"。
  本包的 `out1` 行**只有一个 int32 列**（`j`），`out0` 行**只有一个常量列**（`qi`），
  都不需要跨行重排 `(i, id)` 对 —— 这正是 AGENTS §0.7 (d) 明写「`v626-vecfill` 能成」的同一个理由。
- 不是"逐查询 V→S"（§0.2 的 `q-vs` 立项）：本包**不减少** `GatherMask → rsvdCnt` 的那一次 V→S；
  它只是把 V→S **之后**的标量写回量从 `2kk` 降到 `≤14`（见 §2.2）。`q-vs` 那条路要动的是 `GatherMask` 的批结构，
  与本包正交（见 §9 第 3 条）。

---

## 2. 四条改动

行号：v2023 的 `RadiusGlobalCSR` = **L4353–L4887**（v2020 是 L4331–L4794）。

### 2.1 阶段 5 写 `out1`：`kk` 次标量 GM 存 → `Duplicate` + int32 插入 + `Cast` + 1 次 DMA

**v2020（原 L4717–4720）**：命中 j 逐个插进 `u.tmp`（**float** 张量）做插入排序，然后

```cpp
for (int32_t t = 0; t < cnt; ++t)  { a.o1[slot + t] = (int64_t)(int32_t)u.tmp.GetValue((uint32_t)t); }
for (int32_t t = cnt; t < (int32_t)kk; ++t) { a.o1[slot + t] = -1; }
```

两条循环加起来**恰好 `kk` 次标量 GM 存**（命中段 + 空槽段），`kk = 64` 时每查询 64 次，
外加每次插入排序的 `u.tmp.GetValue/SetValue`（float，UB 标量访问）。

**v2023（L4731–L4778）**：

```cpp
Duplicate(u.row32, (int32_t)-1, (uint32_t)kk8);      // 整行 -1（V）
PipeBarrier<PIPE_ALL>();                            // V 写 → S 读写
... 同一个插入排序，但槽是 u.row32（int32）、比较也是 int32 ...
PipeBarrier<PIPE_ALL>();                            // S 写 → V 读
Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8); // int32 → int64（V）
PipeBarrier<PIPE_V>();
SetFlag<HardEvent::V_MTE3>(0); WaitFlag<HardEvent::V_MTE3>(0);
DataCopyPad(gO1[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
pCN[(uint32_t)qi] = (float)(int32_t)cnt;
SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);
```

**为什么等价**：`u.row32` 先被整行投毒成 `-1`，插入排序只覆写 `[0, cnt)`，
所以 `Cast` 出来的 int64 行 = `[0,cnt)` 为升序 j、`[cnt,kk)` 为 `-1` —— 与 v2020 两条循环
写出的 `kk` 个 int64 **逐字节相同**（`-1` 的 int64 编码都是 `0xFFFFFFFFFFFFFFFF`）。
插入排序的**比较与移动顺序**一字未改（同一剪枝：`cnt >= kk` 时先与末位比、再右移覆盖末位），
只把 float 值域换成 int32 值域 —— j 是整数下标，两个域里都是精确值 ⇒ 比较结果恒同。

**`nhx == 0` 是自动快路**：`Duplicate` 已经把 `row32` 铺成整行 `-1`，命中循环不执行、`cnt` 保持 0
⇒ 直接 `Cast` + `DataCopyPad` 写出整行 `-1`。**零插入、零新增分支**（不是单独一条 `if`）。

**依赖的三条真机事实**（全部是本仓已判过的读数，不是外推）：

1. `Cast(int64 ← int32)` 可用 —— `v809` 判题 8/8 Pass（AGENTS §0.8 第 1 条）。
2. `Duplicate<int64_t>` **不可用** ⇒ 加宽写必须走 `Duplicate(int32) + Cast + DataCopyPad(blockCount=1)`。
3. `Cast`(V) → `DataCopyPad`(MTE3) 是**跨队列**，`PIPE_V` 管不到搬运起点 ⇒ 必须显式 `V_MTE3` 事件对
   （v1975 · C5 真机实锤）。写入 `u.hits` 的 int64 视图后，下一查询的 `GatherMask` 要覆写 `u.hits`
   ⇒ 还必须有 `MTE3_V` 等待（v1982 · 修 2/4 的同一条 WAR 竞态）。

**`row64` 不新开 UB 槽**：`u.hits` 是 `pcap = 4096` lane 的 int32（16 KB），
`ReinterpretCast<int64_t>()` 后正好是 **2 048 lane int64**，而 `a.k ≤ 2048`
⇒ 容量**恰好**够，UB 零增长（见 §3）。

### 2.2 阶段 6 写 `out0`：`nq * kk` 次标量 GM 存 → 每查询 1~2 次 `Duplicate` + 1 次 DMA

**v2020（原 L4784–L4791）**：

```cpp
for (int32_t t = 0; t < (int32_t)nq; ++t) {
    const int32_t cnt = (int32_t)(u.dd.GetValue((uint32_t)t) + 0.5f);
    for (int32_t s = 0; s < (int32_t)kk; ++s) {
        a.o0[slot + s] = (s < cnt) ? qi : (int64_t)-1;
    }
}
```

每核 `nq × kk` 次标量 GM 存（c4 每核若 500 查询 × 64 ≈ **32 000 次**）。

**v2023（L4855–L4886）**：

```cpp
if (cnt >= kk8) {                                  // ① 全命中：一次 Duplicate，零标量
    Duplicate(u.row32, (int32_t)qi, (uint32_t)kk8);
} else {
    Duplicate(u.row32, (int32_t)-1, (uint32_t)kk8); // ② 整行 -1
    PipeBarrier<PIPE_V>();
    if (cnt > 0) {
        const int32_t cntA = (cnt + 7) & ~7;        // 向量写按 32 B 落盘 ⇒ 长度必须 8 的倍数
        Duplicate(u.row32, (int32_t)qi, (uint32_t)cntA);
        PipeBarrier<PIPE_ALL>();
        for (int32_t s = cnt; s < cntA; ++s) { u.row32.SetValue((uint32_t)s, (int32_t)-1); }  // ≤7 个
    }
}
PipeBarrier<PIPE_ALL>();
Cast(u.row64(), u.row32, RoundMode::CAST_NONE, kk8);
PipeBarrier<PIPE_V>();
SetFlag<HardEvent::V_MTE3>(0); WaitFlag<HardEvent::V_MTE3>(0);
DataCopyPad(gO0[(uint32_t)slot], u.row64(), {1u, (uint32_t)(kk8 * 8), 0u, 0u, 0u});
SetFlag<HardEvent::MTE3_V>(0); WaitFlag<HardEvent::MTE3_V>(0);
```

**为什么必须 `cntA = (cnt+7)&~7`**：向量写按 **32 B** 落盘、不按 `calCount` 截断（AGENTS §4 第 1 条，
真机 `ACL error 507035` 的成因）。所以「把 `[0,cnt)` 写成 `qi`」只能用 8 的倍数的长度，
多写的 `[cnt, cntA)`（**至多 7 个** int32）必须标量补回 `-1`。这 7 个是**上界**，不是平均：`cnt` 落在
8 的倍数上时补 0 个。

**逐 op 对照（每查询，kk = 64）**：

| | v2020 | v2023 |
|---|---|---|
| 标量 GM 存 | 64 | 0（`cnt % 8 == 0` 或满 K）～ 7 |
| UB 标量 `SetValue` | 0 | ≤ 7 |
| 向量 op（`Duplicate`/`Cast`） | 0 | 3（1 或 2 个 `Duplicate` + 1 个 `Cast`） |
| DMA（`DataCopyPad`） | 0 | 1 |
| 屏障 | 1（循环外 1 道） | 3~4 |

**阶段 6 的 hazard 未变**：`pCN`/cnt 值活在 `out0` 的 scratch 里，所以所有 cnt 必须在任何核
开始写 `out0` **之前**读进 UB —— 这就是 `syncAll()` #5 的作用，本包**原样保留**（7 道 `SyncAll` 一道不少）。

### 2.3 阶段 5 铺池：逐格 4×`Duplicate` + 2 道 `PIPE_ALL` → 整段一次投毒

**v2020（原 L4630–4658）**：每个邻格（c4 是 9 个、c6 更多）

```cpp
Duplicate(u.ppx[wr], POISON, span);  Duplicate(u.ppy[wr], POISON, span);
Duplicate(u.ppz[wr], POISON, span);  Duplicate(u.ppj[wr], -1.0f, span);
PipeBarrier<PIPE_ALL>();             // V 投毒 → MTE2 覆写
... 3~4 次 DataCopyPad ...
PipeBarrier<PIPE_ALL>();
```

⇒ 9 邻格 = **36 次 `Duplicate` + 18 道 `PIPE_ALL`**，外加循环外一段 `if (al > used)` 的 4 次补毒。

**v2023（L4676–L4702）**：循环前**一次性**把 `[0, al)` 整段投毒

```cpp
Duplicate(u.ppx, POISON, al);  Duplicate(u.ppy, POISON, al);
Duplicate(u.ppz, POISON, al);  Duplicate(u.ppj, -1.0f, al);
PipeBarrier<PIPE_ALL>();
for (s < nsl) { 3~4 次 DataCopyPad; wr += (ccnt+7)&~7; }
PipeBarrier<PIPE_ALL>();
```

⇒ **4 次 `Duplicate` + 2 道 `PIPE_ALL`**（每查询，与邻格数无关）。

**为什么逐位等价**：v2020 保证的是「每个 span 的 `[ccnt, span)` 尾巴被投毒」+「整池末段 `[used, al)` 补毒」。
全域投毒 `[0, al)` 覆盖这两者（`used ≤ al`），而 `DataCopyPad` 只写 `[wr, wr+ccnt)`、不同 `wr` 互不重叠，
**不会**把毒值写出去。`al = al64 = (used+63)&~63` 是 `CompareScalar` / `GatherMask` 的 64 对齐硬要求
（同 v2020）。唯一的语义差别是**被投毒的区域更大**（`[0,al)` 而不是"各 span 的尾 + 末段"），
但 `[0, used)` 里所有 span 的 `[ccnt, span)` 尾本来也要投毒，且向量 lane 只读 `[0, al)` ⇒ 读到的值集合完全相同。

**顺带去掉的一段**：v2020 循环外那段 `if (al > used) { 4×Duplicate; PIPE_ALL; }` 整块删除（已被全域投毒吸收）。

### 2.4 阶段 3 读直方图：40 行逐行 DMA → 一次读 8 行

**v2020（原 L4501–4507 与 L4521–4527，点直方图与查询直方图各一份）**：

```cpp
for (b2 = 0; b2 < 40; ++b2) {
    DataCopyPad(u.dd, gPH[b2*C], {1u, (uint32_t)(C*4), 0u,0u,0u}, padF);
    PipeBarrier<PIPE_ALL>();
    Add(u.cAcc, u.cAcc, u.dd, C);
    if (b2 < bid) { Add(u.hrow, u.hrow, u.dd, C); }
    PipeBarrier<PIPE_ALL>();
}
```

⇒ 每份直方图 **40 次 DMA + 80 道 `PIPE_ALL`**，两份合计 **80 次 DMA + 160 道**。

**v2023（L4532–L4576）**：

```cpp
for (b2 = 0; b2 < 40; b2 += 8) {
    DataCopyPad(u.hblk, gPH[b2*C], {1u, (uint32_t)(8*C*4), 0u,0u,0u}, padF);   // 一块 8 行
    PipeBarrier<PIPE_ALL>();
    for (r = 0; r < 8; ++r) {
        Add(u.cAcc, u.cAcc, u.hblk[r*C], C);
        if (b2 + r < bid) { Add(u.hrow, u.hrow, u.hblk[r*C], C); }
        PipeBarrier<PIPE_V>();
    }
}
PipeBarrier<PIPE_ALL>();
```

⇒ 每份 **5 次 DMA + 5 道 `PIPE_ALL`**，两份合计 **10 次 DMA + 10 道**（80→10、160→10）。
`Add` 的条数不变（每份 40 条 `cAcc` + ≤40 条 `hrow`），变的是**DMA 次数与跨队列屏障数**。
`if (b2 + r < bid)` 与 v2020 的 `if (b2 < bid)` 是同一个前缀判定（`r` 只是把 `b2` 拆成组内序号），
所以 `cOff/cMy/cTot` 与 `qOff/qMy/qTot` **逐位相同** —— 这是阶段 4/5/6 的分区依据，必须逐位保。

**`u.hblk` 是免费的中转**：8 × C floats = 8 × 1024 × 4 = **32 KB**，完全铺在 `u.ppx` + `u.ppy` 的地址上
（阶段 3 时这两块还没被池写过，阶段 5 才用）⇒ 总 UB 零增长。`8*C*4` = 32 000（3D，C=1000）
或 32 768（2D，C=1024）B，都是 32 B 的倍数 ⇒ 满足 `DataCopyPad` 的 blockLen 口径。

---

## 3. UB 布局：只加了 8 KB，峰值仍是 188 KB 口径

`RadiusCsrUB` 的成员与字节偏移（v2020 原值，一个都没动）：

```
cOff 0      cMy 5120    cTot 10240   qOff 15360  qMy 20480   qTot 25600
cAcc 30720  qAcc 35840  hrow 40960
ppx 46080   ppy 62464   ppz 78848    ppj 95232   dd 111616   tmp 128000
msk 144384  hits 144896 (16 KB)      qcb 161280  qif 162816
raw 163328  halves 169472  [v2020 尾 = 172544]
```

**新增（只有这两块，其余全部复用）**：

| 成员 | 偏移 | 大小 | 用途 |
|---|---|---|---|
| `row32`（int32 × 2048） | **172 544** | 8 192 B | 整行 int32：插入排序落点 + `Duplicate` 目标 + `Cast` 源 |
| `hblk`（float × 8192） | **46 080** | 32 768 B | 阶段 3 的 8 行中转 —— **叠在 `ppx`+`ppy` 上**，零增长 |
| `row64()`（`hits` 的 int64 视图） | 144 896 | 16 384 B | 整行 int64 的 `Cast` 目标 + DMA 源 —— **不新开槽** |

`static_assert` 三道（`v2023` 新增两道）：

```cpp
static_assert(169472 + 3 * 512 * 2 <= 192512, "v2020 csr UB end");                                  // 172544
static_assert(172544 + 2048 * 4 <= 192512, "v2023 int32 row buffer in the free UB tail");            // 180736
static_assert(46080 + 8 * 1024 * 4 <= 78848, "v2023 8-row hist staging aliases ppx+ppy only");        // 78848
```

⇒ **UB 峰值 180 736 B = 176.5 KB ≤ 188 KB**（v2020 是 172 544 B），`hblk` 与 `row64` 零净增。

**`row64` 的越界安全**：`hits` 是 `pcap = 4096` lane 的 int32（16 384 B，`[144896, 161280)`）。
`ReinterpretCast<int64_t>()` 在同一段字节上重新解释，**无论它保持 4096 lane 还是减半成 2048 lane**，
本包对所有 `row64` 的 op（`Cast` 的 dstCount、`DataCopyPad` 的 `kk8*8` B）都只用**前 `kk8 ≤ 2048` lane
= 16 384 B**，恰好等于 `hits` 的容量 ⇒ 永远不越过 `161280`（`qcb` 的起点）。
这道静态边界已经写成 `a.k ≤ 2048` 的入场门（AGENTS §0.3 的常数真源），不是靠巧合。

**为什么 `hblk` 敢叠在 `ppx`/`ppy` 上**：阶段顺序是「1 bbox → 2 装箱 → 3 直方图/格表 → 4 摊点表 →
5 池 + 命中 → 6 写 out0」，`hblk` 只在阶段 3 活，`ppx`/`ppy` 只在阶段 5 活，中间隔着 6 道 `SyncAll`
与阶段 4 的整段重写 ⇒ 生命周期不相交。`static_assert` 把"只叠 `ppx`+`ppy`、不越到 `ppz`"钉成编译期约束。

---

## 4. 屏障账（每查询，c4 口径 kk = 64、9 邻格）

| 项 | v2020 | v2023 | 说明 |
|---|---|---|---|
| `PIPE_ALL`（铺池） | 18 | **2** | §2.3 |
| `Duplicate`（铺池，向量 op） | 36 | **4** | §2.3 |
| `DataCopyPad`（铺池） | 36 | 36 | 不变（真正的负载） |
| 标量 GM 存（写 `out1`） | 64 | **0** | §2.1 |
| 新增 `PIPE_ALL`（`out1` 写回） | 0 | 2 | V→S、S→V 各一 |
| 新增 `PIPE_V` + `V_MTE3`/`MTE3_V` | 0 | 1 + 2 对 | `Cast` → DMA 的跨队列必需 |
| `PIPE_ALL`（阶段 3，**每核**） | 160 | **10** | §2.4 |
| `DataCopyPad`（阶段 3，**每核**） | 80 | **10** | §2.4 |

`PipeBarrier<PIPE_ALL>` 的价按 **1.04 cycle/道**（AGENTS §0.5 第 3 条，`v836` 校准）。
⇒ 铺池那 16 道只省 ~17 cycle/查询 —— **这一条的价值不在屏障本身，而在 32 次 `Duplicate` 与
「每格一次 V→MTE2 全互斥」变成「一次投毒、DMA 全部并发」**。
阶段 3 的 150 道省 ~156 cycle/**核**，同理：真价值是 **70 次 DMA 的固定开销**。

---

## 5. 六道门读数（逐字，本机，2026-11-29）

| # | 命令 | 读数 |
|---|---|---|
| 1 | `python -B build/_prefire_check.py ops/radius/v2023-csr-turbo` | `[WARN] v2023-csr-turbo (0 err / 0 warn)` · `RESULT: PASS` |
| 2 | `python -B build/_suite_vec.py v2023-csr-turbo` | `RESULT: PASS (0 个用例不一致 / 共 29)` |
| 3 | `python -B build/_suite_cells.py v2023-csr-turbo` | `RESULT: PASS (0 个用例不一致 / 共 8)` |
| 4 | `python -B build/_suite_seg.py v2023-csr-turbo` | `RESULT: PASS (0 个用例不一致 / 共 13)` |
| 5 | `python -B build/v1032_pc.py v2023-csr-turbo 40` | `RESULT: PASS (0 个用例不一致 / 共 8)` |
| 6 | `python -B build/v2023_csr/test_csr40.py` | `RESULT: PASS (18 个用例：40 线程真同步 A/B 逐字节相同 + 全覆盖 + 每核 ok 计数一致)` |

> 门 1 的 `[WARN]` 是脚本自身的固定提示（"没加 `--parent`，新增行只报不拦"），不是本包的告警：
> **0 err / 0 warn**。
> 门 5 的用例表里 `cells-c4like-dense64` **名实不符**（AGENTS §4 (d-2)：它实际是 `h ≫ k` 超稠密档），
> 脚本在冻结区不改 —— 本包只把它当"分派链没坏"的语义证据，不当密度证据。

### 5.1 门 6 逐用例（`ok` = 该核是否留在 CSR 臂；`nqsum` = Σnq 是否等于 m；`unw` = 未写槽数）

```
c4like-sparse-d2      n=4096  m=1024 d=2 k=64  r=0.06  f16=0 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
c4like-sparse-d2-ign  n=4096  m=1024 d=2 k=64  r=0.10  f16=0 ign=1 same=1  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d2-hgtk-ign     n=4096  m=1024 d=2 k=64  r=0.40  f16=0 ign=1 same=1  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d2-k128         n=4096  m=1024 d=2 k=128 r=0.40  f16=0 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
c5like-sparse-d3-f16  n=4096  m=1024 d=3 k=64  r=0.20  f16=1 ign=1 same=1  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
dense-d3-f16-hgtk     n=4096  m=1024 d=3 k=64  r=0.40  f16=1 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
sparse-d3-fp32-ign    n=6144  m=1536 d=3 k=64  r=0.20  f16=0 ign=1 same=0  A==B:True ok=40/40 nqsum=1536/1536 unw=0/0 PASS
c5scale-d3-f16        n=16000 m=2048 d=3 k=64  r=0.20  f16=1 ign=1 same=1  A==B:True ok=40/40 nqsum=2048/2048 unw=0/0 PASS
c5scale-d3-fp32-dens  n=16000 m=2048 d=3 k=64  r=0.25  f16=0 ign=0 same=1  A==B:True ok=40/40 nqsum=2048/2048 unw=0/0 PASS
dense-r050-d3-f16     n=4096  m=1024 d=3 k=64  r=0.50  f16=1 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
overfull-cell-hot-d2  n=10000 m=1024 d=2 k=64  r=0.06  f16=0 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
overfull-cell-hot-d3  n=10000 m=1024 d=3 k=64  r=0.20  f16=1 ign=1 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
r0-allminus           n=4096  m=1024 d=2 k=64  r=0.00  f16=0 ign=0 same=0  A==B:True ok=0/40  nqsum=1024/1024 unw=0/0 PASS
degenerate-bigr       n=4096  m=1024 d=2 k=64  r=8.00  f16=0 ign=0 same=0  A==B:True ok=0/40  nqsum=1024/1024 unw=0/0 PASS
nhx0-d2-tinyr         n=4096  m=1024 d=2 k=64  r=0.002 f16=0 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
nhx0-d3-f16-tinyr     n=4096  m=1024 d=3 k=64  r=0.01  f16=1 ign=1 same=1  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
fullk32-d2            n=8192  m=2048 d=2 k=32  r=0.30  f16=0 ign=0 same=0  A==B:True ok=40/40 nqsum=2048/2048 unw=0/0 PASS
k128-d3-f16           n=4096  m=1024 d=3 k=128 r=0.40  f16=1 ign=0 same=0  A==B:True ok=40/40 nqsum=1024/1024 unw=0/0 PASS
```

（`nhx0-d2-tinyr` 在脚本的打印里显示成 `r=0.00`，因为打印用 `%.2f`；实际参数是 `r=0.002`。）

**AGENTS §9 ⑳ 的三条要求**（依赖"每核工作量/核数"的分支必须另跑 `bn=40` 并报计数）：

1. **每核 `ok=0/1` 计数**：16 个用例 `ok=40/40`（全部 40 核留 CSR），
   只有 `r0-allminus`（`r=0` ⇒ 入场门）与 `degenerate-bigr`（`r=8` ⇒ 网格退化）是 **`ok=0/40`**
   —— 这两条是**预登记的、必须一致回退**的用例，`A==B` 仍为 True（标量链逐字节相同）。
2. **`Σnq == m`**：18/18 用例都是 `nqsum = m/m`。
3. **`unwritten == 0`**：18/18 用例都是 `unw=0/0`（输出区 `-999` 哨兵一个不剩）。
   ⇒ 本包的整行 `DataCopyPad` **覆盖了每一个槽**，没有漏写。

### 5.2 新增的 4 条用例（正对本包改动）

| 用例 | 打的洞 |
|---|---|
| `nhx0-d2-tinyr` | `real > 0`（邻域有 500+ 点）但每查询 `nhx == 0` ⇒ 阶段 5 的**整行 -1 快路**跑满全程 |
| `nhx0-d3-f16-tinyr` | 同上 + D=3 + fp16 + `ignore_same_index` + 同集 |
| `fullk32-d2` | `cnt >= kk` ⇒ 阶段 6 **只发 1 次 `Duplicate`** 的快路 + `k=32` 入场下界。**注意**：`k=32` 要求 `m ≥ ~1600` 才能过 scratch 容量门 `o + 32 ≤ 8*m*k`（`histB` 两份就 320 KB），所以用 `n=8192/m=2048` |
| `k128-d3-f16` | `kk = 128` 的整行落盘边界（`DataCopyPad` blockLen = 1024 B）+ D=3 fp16 |

> 脚本是 `build/v2023_csr/test_csr40.py`（**新建**，由 `build/v2020_csr/test_csr40.py` 生成：
> 只改 `PKG` 并追加 4 条用例，其余 14 条逐字沿用；生成器 `build/v2023_csr/_mk.py`）。
> 冻结区的 `build/v2020_csr/test_csr40.py` **一个字节都没改**。

---

## 6. 预登记判据（**发炮前就写死，不许事后改**）

全部 `[UNVERIFIED]`：本机无 NPU、无判题额度，**六道门只证语义，性能一个字都不许声称**。

**预期收益（按 AGENTS 的价目律算，`[UNVERIFIED]`）**

单价：标量 GM 存 **73 cycle/次**（`OPLAW.md` §2，`v886` 的 68/78 与 `celltab` 的 73.4 定在 73）；
`PIPE_ALL` **1.04 cycle/道**；UB 标量访问 7.4 cycle。

| 改动 | 每查询省下的 op | 折算（kk=64） |
|---|---|---|
| §2.1 写 `out1` | 64 次标量 GM 存 − (1 `Duplicate` + 1 `Cast` + 1 DMA + 2 `PIPE_ALL`) | **≈ +4 400 ~ 4 600 cycle** |
| §2.2 写 `out0` | 64 次标量 GM 存 − (3 向量 op + 1 DMA + ~3 屏障) | **≈ +4 400 ~ 4 600 cycle** |
| §2.3 铺池 | 32 次 `Duplicate` + 16 道 `PIPE_ALL` | **≈ +150 ~ 200 cycle** |
| §2.4 阶段 3（每核） | 70 次 DMA 固定开销 + 150 道 `PIPE_ALL` | **≈ +7 000 ~ 21 000 cycle/核** |

**⚠️ 这个账自己就会露馅，必须写在明面上**：若 c4 每核真有 500 条查询，
`§2.1+§2.2` 的 9 000 cycle/查询 × 500 = **4.5 M cycle**，而 c4 的整段墙钟只有
`449.559 µs × 1.8 GHz ≈ 8.1 × 10^5 cycle` —— **比总量大 5 倍，物理上不可能**。
⇒ 两种和解，**必须有一个成立**：

- (a) **标量 GM 存是写合并/无依赖排空的**，实际单价远低于 73（73 是"读/依赖"口径）；
- (b) **c4 的 `m` 远小于 2 × 10^4**（`m(c4)` 至今未测，AGENTS §0.3 明写"别当已知量"）。

`[UNVERIFIED]` 的**预期区间**（刻意给宽，不许当点估计）：

- **c4：−2% ~ −8%**（−9 ~ −36 µs），**c5：−2% ~ −8%**（−4 ~ −16 µs）；
- **c3：−1% ~ −5%**（阶段 3 的 DMA 数省得最多，c3 的每核查询少 ⇒ `out0` 那半收益小）；
- **c6：−1% ~ −5%**（c6 `n < 8192`、`k < 64` ⇒ `kk` 小、每查询省得少，但阶段 3 的固定开销占比更大）；
- **c1/c2/c7/c8：0**（这四格 `blockDim = 20`，`bn != 40` ⇒ 本臂**根本进不去**，构造性无变化）。

**反证条件（满足任意一条即判本包"机制不成立"）**

1. **c4 的改善 < 4.5 µs（1%）且 c5 < 2 µs（1%）** ⇒ 「标量 GM 存是这条臂的主要成本」被推翻
   ⇒ 剩余预算应转去 `q-vs`（把 `GatherMask → rsvdCnt` 的每查询 V→S 改成每批一次），
   **不要**继续在这条路上加码。
2. **c6 变慢 ≥ 3 µs** ⇒ 与 v2016 fasttail 同一条反向陷阱（见 §7），立刻停手查阶段 5/6 的
   `kk` 小值档（c6 `k < 64` 时 `kk8` 小，`Duplicate`/`Cast` 的固定开销占比升高）。
3. **任何一格出现 WA / RE** ⇒ 先查 `o1` 的 64 B 对齐门与 `Cast` 的 8 lane 粒度，
   再看 `MTE3_V` 是否被优化掉（参考 §2.1 第 3 条）。
4. **c3 变慢** ⇒ 阶段 3 的 8 行整块 DMA（`8*C*4` = 32 768 B）在真机上若有 64 KB 以下的
   单块搬运惩罚，需要退回 4 行一组（`hblk` 只需 16 KB，仍叠在 `ppx` 上，UB 更宽裕）。

**加分口径（报账规矩，AGENTS §0.7 第 9 条 (b)）**：
`score = 100/(1+ln(t/tbest)/ln1.5)`，四步一步不能跳：**比值 → ÷ 0.405465 → +1 → 100 ÷**。
本次**不预登记分数**（`tbest` 是跑步机，必须用发炮那一刻 `build/_read_shot.py` 打印的那一套现算）。

---

## 7. c6 回归：v2016 fasttail 的记录（**只记录，不修**）

**背景**：v2020 真机 c6 = **287.036 µs**，而 v2014 是 **256.105 µs**（+30.9 µs，−12%）。
可疑元凶是 v2016 的 "c6-A / c6-B fasttail"（批级 512 档掩码组内落位 + 一趟扫完剩余 tile 的一次域压实）。

**本次核对的事实**（不掺推测）：

1. `grep "v2016|fasttail"`：
   - `v2014-c3q40-il8/op_kernel/radius.cpp`（md5 `0d192f9be11108a893f21f45c3427296`）：**0 处**。
   - `v2020-csr-fast` / 本包：**7 处**，行号 3757 / 3840 / 3887 / 3909 / 3919 / 3932 / 3954。
2. `RadiusUbDirect` 的函数范围：v2023 = **L3544–L4055**，v2014 = **L3456–L3984**。
   ⇒ **7 处 v2016 标记全部落在 `RadiusUbDirect` 内部**，其余任何一条臂（`RadiusGlobalCSR`、
   `RadiusSmallDirect`、`RadiusQueryCells`、`RadiusGridScan*`、`RadiusScanQuery`…）**一处都没有**。
3. 对 `RadiusUbDirect` 做 v2014 → v2023 的函数体 diff：
   `529 行 → 510 行，8 个 hunk，+72 / −91`；**前 213 行逐字节相同**（= 入场门 + 池几何 + 512 档扫描骨架），
   **8 个 hunk 全部落在函数体第 214 行之后**，而第 214 行恰好就是第一个 `[v2016 · c6-A]` 标记所在位置。

**结论（分离度）**：**c6 的 256 → 287 回归不在 `RadiusGlobalCSR` 里**。
本包对 `RadiusUbDirect` **一个字节都没动**（全文件 36 个 hunk 全在 `RadiusGlobalCSR` 内，
见 §1），所以本包在 c6 上相对 v2020 的表现是**纯粹由 §2 那四条决定的**；
若 c6 再次变慢，那是新机制的问题，**不能**用"v2016 的锅"解释。

**为什么不在本包修**：AGENTS 第 5 条第 5 款「一个变体只改一件事」。
本包的唯一变量是 `RadiusGlobalCSR` 的四条标量/屏障洞；c6 回归坐在另一条臂上，
混进来就变成"两变量、c6 收益与 c4/c5 收益无法归因"。
**c6 单独另开一炮**（建议变量 = `RadiusUbDirect` 里 `[v2016 · c6-A/B]` 两块的 A/B 拔除），
前置条件 = 本包先给出 c4/c5 的净读数，把基线钉死。

---

## 8. 剩余瓶颈（本包**没动**，明确留给下一炮）

按 `[UNVERIFIED]` 的收益排序：

1. **每查询一次 V→S（`GatherMask → rsvdCnt`）**：这是 AGENTS §0.2 的 `q-vs` 立项，四格共因。
   本次**没有**触碰（§1 末条）。本包只把 V→S **之后**的标量量从 `2kk` 降到 `≤14`，
   若 §6 的反证条件 1 成立，这条路就是下一个必须打的。
2. **阶段 5 的查询批处理（`T = 2` 或 `4`）**：把 `T` 条查询铺进向量宽度，一次算 `T` 条的距离 /
   `CompareScalar` / `GatherMask`，摊薄固定开销。**本次没做**，原因是 UB 容量：
   池占 `4 × pcap × 4 B = 64 KB`，`hblk`（32 KB）与 `row32`（8 KB）已经把空闲尾用掉，
   `T = 2` 需要额外的 `T × kk` 行缓冲与 `T × al` 距离缓冲 —— 必须先砍 `pcap` 或砍 `hblk`，
   属于**另一个变量**（会改变"单格超挤"的回退阈值，动到 §5.1 里 `overfull-cell-*` 那两条的语义边界）。
   建议在 `q-vs` 立项里一起做，别在本包叠。
3. **阶段 1 的 bbox 标量循环**（v2023 **L4426–L4455**）：每核 `n/40 ≈ 500 ~ 1500` 点逐点
   `GetValue` 求 min/max。可换 `ReduceMin`/`ReduceMax`（向量），预计 `[UNVERIFIED]` 每核
   ≈ 1 000 点 × 3 坐标 × 7.4 cycle ≈ 22 000 cycle ≈ **12 µs/核** —— 量级不小，但
   它是 STAGE 1、与 c4/c5 的其余部分串行，且**没有** `[REAL]` 依据，所以本轮排在四条之后。
4. **阶段 3 的逐格标量前缀和**（v2023 **L4551–L4560** 点表 / **L4575–L4583** 查询表）：`for (c2 < C)` 里 5 个 UB 标量 op ×
   1024 格 × 2 份直方图 ≈ **76 k cycle ≈ 42 µs/核**（`[UNVERIFIED]`，按 7.4 cycle/UB 标量访问）。
   这是本包里**最值钱的剩余洞**，但因为要改成"迭代移位相加的 exclusive scan"（会改变
   `cOff/cMy/cTot` 的构造方式 ⇒ 必须逐位复现），风险等级高于本包的四条，**故意留到下一炮单独验**。
5. **`pSJ` 仍把点号 j 存成 float**（`(float)(int32_t)j`）。本包**加了** `n <= 2^24` 的入场门
   （见 §9 第 2 条）把它显式化，但**没有**把 `pSJ`/`u.ppj` 改成 int32。
   若将来要支持 `n > 2^24`，改法是「`__gm__ float *pSJ` → `__gm__ int32_t *pSJ32`、
   `u.ppj` 改 int32、`GatherMask` 的源同步改型」，顺带能省掉每命中的 `RadiusBitsToFloat`。
   属于另一个变量，本包不做。

---

## 9. 新增/改变的入场门（全部是 tiling 标量 ⇒ 40 核同值，回退一致）

```cpp
if (a.n > 16777216) { return false; }              // [v2023] ① pSJ 用 float 存 j 的精确性边界
if (((uint64_t)a.o1 & 63u) != 0ull) { return false; } // [v2023] ② 整行 DataCopyPad 写 o1 ⇒ 64 B 对齐
```

1. **`n <= 2^24`**：`pSJ[dst] = (float)(int32_t)(st + t)`，float 只能精确表示 `< 2^24` 的整数。
   v2020 **已隐含**此界（它也用 float 存 j），只是没写成门。本包把它显式化 ⇒ 超界时**干净回退**
   到通用臂，而不是写出错的下标。判题四格 `n ≤ 65536`，离这条门极远（构造性无影响）。
2. **`o1` 的 64 B 对齐**：`o1 = o0 + m*k*8`，`k` 是 8 的倍数 ⇒ `m*k*8` 是 64 B 的倍数，
   所以只要 `o0` 对齐（v2020 已检查）`o1` 就自动对齐。这条门是**防御性冗余**：
   它让"整行 `DataCopyPad` 的基址必须 32 B 对齐"这条**真机硬约束**（AGENTS §4 第 1 条）
   在 kernel 里可见，而不是靠调用方的巧合。本地 shim **没有**对齐规则 ⇒ 这条门是
   §10 第 1 条风险的唯一本地可见形式。

**没有放松任何既有门**：`a.seg || a.bn != 40`、`a.bid`、`n ≥ 4096`、`m ∈ [1024, 131072]`、
`k ∈ [32, 2048] ∧ k % 8 == 0`、`r > 0`、`r2` 有限、`o0` 64 B 对齐、`nq ≤ pcap`、
`o + 32 ≤ 8*m*k` —— **全部逐字沿用 v2020**。

---

## 10. 风险（按"会不会在真机上炸"排序）

1. **本地 shim 没有 32 B 写粒度与基址对齐规则**（AGENTS §4 第 1 条 / §4 第 7 条）。
   本包新增了 3 个向量写路径（`Duplicate` ×3 处 + `Cast` ×4 处 + `DataCopyPad` ×5 处），
   它们的长度全部是 **8 的倍数**（`kk8`、`cntA`、`kk8*8` B），基址全部 **32 B 对齐**
   （`row32`@172 544、`hblk`@46 080、`hits`@144 896、`o0`/`o1` 的 64 B 门）。
   **本地门 2–6 全绿对这条风险零信息量**。
2. **`ReinterpretCast<int64_t>` 叠在 `u.hits` 上的 WAR**：靠 `SetFlag/WaitFlag<HardEvent::MTE3_V>` 保。
   若真机上该事件对被编译器/流水优化掉，症状是**偶发**读到下一查询的 j（A==B 在本地不会暴露，
   因为本地是顺序模拟）。这是本包最脆的一处，**真机先看 c4/c5 的 A/B 是否变红**。
3. **阶段 3 的 32 KB 整块 DMA**：`8*C*4` 是显式表达式而不是"常量字面量"，
   `_prefire_check.py` 的 A1 规则看不到它的值（它只认纯数字）。已手算：
   2D `8*1024*4 = 32 768`、3D `8*1000*4 = 32 000`，**都是 32 B 的倍数** ⇒ 无 A2 风险。
4. **`u.hblk` 与 `u.ppx/ppy` 的地址别名**：靠阶段顺序 + 6 道 `SyncAll` + `static_assert` 保。
   若将来有人把阶段 3 挪到阶段 5 之后，这条别名会静默出错 ⇒ 已在 `§3` 写死"生命周期不相交"的理由。
5. **`hblk` 的 `Add(u.hblk[(uint32_t)(r*C)], ...)` 是子张量偏移**：
   `r*C` 对 2D 是 `r*1024`、3D 是 `r*1000`。`r*1000*4 = 4000r` B，`4000 = 32 × 125` ⇒ 32 B 对齐 ✓；
   `r*1024*4 = 4096r` B ⇒ 也对齐 ✓。**这条必须写进 NOTES，否则下一炮用 `C=1001` 之类会炸。**
6. **代码体积**：`op_kernel/radius.cpp` 343 806 → **351 543 B**（+7 737）；4 个上传文件合计
   **367 691 B ≤ 390 000**（NOTES.md 不上传，不计入）。AGENTS §3 记录"404 KB ⇒ 全 8 格编译超时"，
   本包留 22 KB 余量 ⇒ 已把新增注释压缩过一轮（初稿 353 674 B）。
7. **`workspace` 仍是 0**：`op_host/radius.cpp` 与基线**逐字节相同**（md5 相同），
   `GetWorkspaceSizes` 没被碰 ⇒ 不会触发 AGENTS §3 第 2 条那个 ≈1.1 ms 的惩罚。

---

## 11. 台账

- **本包 sid：未发**（未提交判题机）。
- 判题机读数（若有）：见下次发炮后的 `build/_read_shot.py` 输出；**本文件不得由 `build/_make_v2020.py`
  这类生成器覆写**（v2020 的 NOTES 是生成的，本文件是**手写**的，血统上不同）。
- 生成/修改时间：2026-11-29，本机（Windows，无 NPU）。
