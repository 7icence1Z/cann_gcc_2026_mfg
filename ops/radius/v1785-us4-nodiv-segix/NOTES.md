# v1785-us4-nodiv-segix —— µs 四格专属：`/12` 整数除法清零 + 命中直写 + 跨批免重建表

**状态：`sid：未发`。** 本机无 NPU、无 CANN 工具链 ⇒ 包内所有耗时/收益一律 `[UNVERIFIED]`；
下面所有 `PASS` 只是**语义**对拍的读数（AGENTS §7：仿真只证语义，不许当性能证据）。

## 1. 血统与唯一变量

* **血统包**：`ops/radius/v1770-splitkey`（整目录复制，未改任何既有包）。
  父包 md5：`op_host/radius.cpp` `c281f275527b9b83538cd82513bfc720`、`op_kernel/radius.cpp` `84254a5a15778240603f4df2c0f4c20c`、
  `op_kernel/radius_tiling.h` `1036a15004028cf2b3069319c56a7618`、`op_kernel/tiling_key_radius.h` `c34c69a6ddb6e9922249c51e8a2a1e88`、
  `NOTES.md` `b096b12d505e278d2a4ee9316a8cf52a`。
* **本包 md5**：`op_kernel/radius.cpp` `b4d06f908fd9e4209f172b3df292ef50`（**全文唯一被改的文件**）。
  另外三个上传文件与父包**逐字节相同**（`SAME`，md5 同上）—— 这是本包对"只改 `op_kernel/radius.cpp`"这条硬约束的机械证明。
* **唯一变量**：**µs 四格（c1/c2/c7/c8，`SMALL_US == true` 的独立内核实例）里的两处改造**，
  两处都靠 `SMALL_US` 这个**编译期模板轴**与 ms 四格（`SMALL_US == false`）物理隔离：

| # | 改什么 | 只在哪一档生效 | 行（本包） |
|---|---|---|---|
| ① | `GatherMask` 的 src0 从字节偏移表 `ix` 换成**块内下标表** `ixi` ⇒ 取出循环**整条 `/ (DD*4)` 除法消失**（c1/c7 的 `/12`、c7/c8 的 `/8`）；并加 `sk.burst` **直写快路**，跳过 `RadiusPut2` 的逐命中分支 | 只有 `SMALL_US` | 1009–1013、1131–1148、1340–1345、1355–1460 附近 |
| ② | `RadiusRunSegVecF32`（c2 专属）跨批时 `ix`/`ixi` **两张表只在首发生成一次**，后续批次 `skipTab = true` 免建 | 只有 `SMALL_US` | 1988–2020 |
| ③ | 把 `SMALL_US` 这个轴**接进 `RadiusGridScan` 的函数体**（模板第三轴 + `skipTab` 形参），并把 `RadiusRunRange` 里两个 `RadiusGridScan` 调用点与 `RadiusRunSegVecF32` 调用点接上该轴 | 结构性 | 940–948、2073、2092、2059 |

`tiling_key_radius.h` / `op_host/radius.cpp` / `op_kernel/radius_tiling.h` **一个字节都没动**：
本包不新增 tiling key、不改 host、不改轴声明 —— v1770 已经把 `SMALL_US` 这条轴和两套物理 kernel 建好了，
本包只是**第一次真的把 µs 那一套的内核体改掉**（v1770 的 µs 档当时只有"裁掉 cells 臂"这一件事）。

## 2. 优化①：c1/c7/c8 的零除法 + 直写

### 2.1 机制

基线（v1770，继承 v427）为了"一张表顶两张"，让 `GatherMask` 的 src0 吃**字节偏移表** `ix[e] = e*(DD*4)`，
于是取回值必须 `/ (DD*4)` 还原块内下标：`D=3` 除 12、`D=2` 除 8（**常量除法 ⇒ 折成 mul+shift，不是 div 指令**，
但仍是每命中 2~3 条标量 op，且是 V→S 之后**唯一无法向量化**的那一步）。

本包在 `SMALL_US` 档把 `oIX`（父包注释里明写"保留的空槽、已无消费者"）改成**块内下标表** `ixi[e] = e`：

```
GatherMask(sel, ixi, mk8.ReinterpretCast<uint32_t>(), true, nvu, {1, 1, 0, 0}, selv);
```

* **UB 布局零改变**：`oIX` 本来就预留 `NB*4 B`，`ixi` 是 `int32 × NB` ⇒ 容量逐字节相同，
  所有槽地址与父包一致（这是本改动敢碰 UB 的唯一前提；AGENTS §5 第 5 条"加代码会惩罚没碰的 shape"在这里不适用）。
* **除法的可证性**：`GatherMask` 的语义是"掩码为 1 的位置上取 src 的**值**"，src0 换成 `ixi` 后取回的正是 `hit` 本身
  ⇒ 取出循环里 `nbase + (int64_t)hit` 直接成立，**不再有除法**。
  在 ms 实例里同一行仍是 `SMALL_US ? w : w/(DD*4)`，`SMALL_US` 是编译期常量 ⇒ ms 那一份折叠回父包形态。
* **造表代价（0 新增循环）**：种 8 项标量 `SetValue`，然后**倍增**：

```
Adds(ixi[w], ixi[0], (int32_t)w, w);      // 源段 [0,w) 已正确 ⇒ 一次写完 [w,2w)
```

  形态**逐字同 `v719-tabdouble` L1151**（判题 8/8 Pass、八格全有读数，`Adds<int32_t>` 在 ntab=448 下至少跑了 3 轮）
  ⇒ 只用**已真机证过的** `Adds<int32_t>`，不用 `Muls`/`Cast`/`ArithProgression`/`CreateVecIndex` 那一族（4/4 RE）。
  `NB=2048` 时共 `log2(2048)-3 = 8` 条向量 op、写满 2040 lane ≈ **32 拍 ≈ 0.02 µs/核**（每核一次性），
  且**没有标量尾巴**（纯 2 的幂倍增，少一条错路；父包 `ntab` 非 8 倍数时才需要补尾巴）。
* **直写快路**：`fast = SMALL_US && sk.burst`。`sk.burst`（= `bs`）的四条守卫已逐条证过
  "本 chunk 的槽区间 `[sbase, sbase+nslot)` 完整归本核"，而循环写的槽 `qrow+cntq` 全在该区间内
  ⇒ 与 `RadiusPut2` 的 burst 支**逐槽等价**，于是直接
  `sk.u0.SetValue((uint32_t)((qrow - sk.ubase) + cntq), qi); sk.u1.SetValue(..., g);`
  —— 省掉**逐命中**的 `if (sk.burst)` 与 `RadiusPut` 的两条区间判断。
  写回仍是 64-bit `SetValue`（`v372`/`v626` 真机形态），`v775` 的成对 `sel2.GetValue` **原样保留**。

### 2.2 ⚠ 与简报口径的两处偏离（必须写明，否则后人会以为抄漏了）

1. **直写守卫取 `sk.burst`，不取 `a0==0 && b0 >= a.m*kk && a1==0 && b1 >= a.m*kk`。**
   简报那条是"**整个输出**都归本核"的**更强**形态：判题拓扑 `blockDim=20` 时除首核外 `a0 > 0` 恒成立，
   照抄会让快路在 19/20 个核上**变死码**（`v1032-cellgroup` 的"闸永不成立"就是这类事故）。
   真正需要的守卫只是"**本 chunk** 归属"= `bs` 本身（逐槽写入范围 ⊆ 本 chunk），取它既安全又不死。
   该条件的形式在父包 `bs` 的定义处已完整保留（`a0 <= sbase && b0 >= sbase+nslot && a1 <= sbase && b1 >= sbase+nslot`）。
2. **没有建 `ixi64`。** 简报给了两条造 `ixi` 的路：① 借 `ix64` 循环顺手 1 行 64-bit `SetValue`；② 用 `Adds<int32_t>`。
   本包按简报自己的推荐取 ②：① 的代价是**每核多 ntab/2 次标量 `SetValue`**（`ntab=2048` ⇒ 1024 次 ≈ 5 µs，比 c1 整格还贵），
   ② 是 8 条向量 op ≈ 0.02 µs。选了 ② 之后 `ixi64`（`int64 × NB/2` 的同址视图）**没有消费者**，建它就是死代码，故不声明。

### 2.3 账单（全部 `[UNVERIFIED]`，本机无实测能力）

* 每命中省：1 次常量除法（mul+shift ≈ 2~3 条标量 op）+ 3 条分支（`if (sk.burst)` + 两条区间比较）。
* c1 量级：`blockDim=20`、`m=75` ⇒ 每核约 4 条查询；每核命中数 ≤ `nq*kk`，判题数据稀疏（命中率 10~20%）
  ⇒ 每核数十~上百次命中 ⇒ **预期 c1 −0.1 ~ −0.3 µs**。
* c7/c8 同量级（fp16、`m` 同档）。
* 代价：`+1` 道 `PipeBarrier<PIPE_ALL>`（种 → 第一条 `Adds`）+ `8` 道 `PipeBarrier<PIPE_V>`（约 1 拍/道）
  + 2040 lane 的向量写 ⇒ **≈ 0.02 µs/核**，与收益差一个数量级以上。

## 3. 优化②：c2 的跨批 `skipTab`

`RadiusRunSegVecF32` 现在是"逐 batch 调一次 `RadiusGridScan`"，而 `RadiusGridScan` 每次都从零建
`ix`（`ntab/2` 次 64-bit `SetValue`）与 `ixi`（8 条向量 op）。**一个核跨多个 batch 时这是纯重复劳动。**

### 可证性（三条，缺一条不成立）

1. **表内容只依赖编译期量**：`ix[e] = e*(DD*4)`、`ixi[e] = e`，与批号 / 查询 / 块号**都无关**；
   而 `ntab = min(n, NB)` 里的 `n` 在整个 `RadiusRunSegVecF32` 里**恒为 `a.n`**（旋转只改 `ax.n0` / `ax.head`）
   ⇒ 只要 `n >= NB`，每次调用的 `ntab` 都 `== NB` ⇒ **两槽逐字节相同**。
2. **全程只读**：本包已对全文件 grep 过 `oIXB` / `oIX` 的每一个出现点 —— `RadiusGridScan` 里只有造表段写它们，
   其余全是只读消费（`Gather` 的 src0/索引、`GatherMask` 的 src0、`ixseg` 的只读切片）；函数内**没有任何路径回写**。
3. **偏移是静态常量**：`oIXB` / `oIX` 是 `TPosition::VECCALC` 上的编译期偏移 ⇒ 重入时地址不变。

### 两个守卫（fail-closed）

```cpp
bool tabOK = false;                                             // 只有"已经成功建过表"之后才允许 skip
const bool skipTab = SMALL_US && tabOK && (a.n >= (int64_t)GrdChunk<DD>::NB);
```

* `tabOK` 挡住"首批是空批被 `continue` 掉、表其实没造"的坑（照抄 `b > lo` 会踩它）。
* `a.n >= GrdChunk<DD>::NB` 取的是 **NB 的上界**（`NB <= 2048`）：`n >= 上界 ⇒ n >= NB` **恒成立**
  ⇒ 不必在这里复刻 `k<64 ∧ D=2 ∧ !fp16 ⇒ NB=512` 那条支路（复刻就会多一个会漂的常量）。
* `RadiusGridScan` 里 `buildTab = !(SMALL_US && skipTab)`；ms 实例里 `buildTab` 恒 `true` ⇒ 折叠回父包。
* 只在一个 batch 时（`b == lo` 唯一一发）**走原路**，`skipTab` 恒 false。

### 账单（`[UNVERIFIED]`）

每多一个 batch、每核省 `ntab/2` 次 64-bit `SetValue`：`ntab=2048` ⇒ 1024 次 × ~4.9 ns ≈ **1.25 µs**；
`ntab=512`（c2 若落 `k<64 ∧ D=2`）⇒ 256 次 ≈ **0.31 µs**。
c2 整格基线约 7 µs ⇒ 若每核跨 2~4 批，**预期 c2 −1.2 ~ −3.7 µs**（这一项是本包的主收益）。
⚠ **反证条件**：若 `m(c2)` 使得每核只跨 1 批（`m(c2)` 至今**未测**，AGENTS §0.3 ④ 已撤销"每核 1 条查询"的旧说法），
则 `skipTab` **一次都不触发**、收益 0 —— 这一发就等于只测优化①。

## 4. 真机 API 依据（不许自己发明形态）

| 用到的东西 | 真机先例 |
|---|---|
| `Adds<int32_t>(dst, src, scalar, count)` | `ops/radius/v719-tabdouble` L1151（判题 8/8 Pass，八格全有读数，`ntab=448` 下 ≥3 轮） |
| `GatherMask(dst, src<int32_t>, mask<uint32_t>, true, calCount, {1,1,0,0}, sel)` | 父包 `v1770`/`v427` L1339 同形；`int32_t` 落点/索引与本地桩的硬断言一致 |
| 64-bit `LocalTensor<int64_t>::SetValue` / `GetValue` | `v429`/`v775`/`v372`/`v626`（判题 8/8 Pass） |
| `PipeBarrier<PIPE_ALL>` / `<PIPE_V>` | 全仓常态；`v719` 每条 `Adds` 后一道 |
| 未用 | `Muls<int32>`(v365) / `int↔float Cast`(v371) / `ArithProgression`(v370) / `CreateVecIndex`+`Muls`(v640) —— 4/4 RE，本包**一个都没碰** |

`(float)(<无符号表达式>)` 强转：**本包新增行里 `(float)` 出现 0 次**（机检见 §5 第 8 条）。

## 5. 门禁读数（本机，只证语义，全部 PASS）

| 门 | 命令 | 读数 |
|---|---|---|
| vec | `python -B build\_suite_vec.py v1785-us4-nodiv-segix` | **PASS　0/29 不一致** |
| cells | `python -B build\_suite_cells.py v1785-us4-nodiv-segix` | **PASS　0/8** |
| seg | `python -B build\_suite_seg.py v1785-us4-nodiv-segix` | **PASS　0/13** |
| golden | `python -B build\_golden_cmp.py v940-c2vec v1785-us4-nodiv-segix` | **PASS　0/8**（逐字节，含 fp16/cells/多批） |
| 判题拓扑 | `python -B build\v1032_pc.py v1785-us4-nodiv-segix 40` | **PASS　0/8**（`bn=40`，A/B 两列） |
| 发炮体检 | `python -B build\_prefire_check.py ops\radius\v1785-us4-nodiv-segix --parent=ops\radius\v1770-splitkey` | **0 err / 0 warn**（差分新增/改动 177 行） |
| **SMALL_US 自建门** | `python -X utf8 -B build\v1770_splitkey_smallus.py v1785-us4-nodiv-segix 1 40` | **PASS　0/74**（37 用例 × bn{1,40}，**`REF == B == T` 三列逐字节**） |
| host 语法 | `python -B build\hostwin\host_syntax_check.py v1785-us4-nodiv-segix` | **PASS** |
| 交付体检 | `CRLF=0 / 裸CR=0 / 控制字符=0`；文件 151589 B；单文件 < 390 KB | 机检 |

* **为什么第 7 行是这一包的要害**：前六道门全部以 `SMALL_US = false` 驱动
  ⇒ 它们只证明"ms 档与父包一致"，对**本包真正改动的那一份实例是零覆盖**。
  `build\v1770_splitkey_smallus.py` 是唯一编出 `RADIUS_HAVE_VEC + SMALL_US = true` 的驱动（三列对拍
  `REF`=标量链 / `B`=ms 档 / `T`=µs 档真身），**74/74 全绿**才是"µs 档改完仍然逐字节正确"的证据。
* 体积读数（x86 g++ `-O2`，**只作量级参照，不是时间**）：同一份源码 `SMALL_US=false` `.text = 139384 B`、
  `true = 98164 B` ⇒ 裁掉 **41220 B（29.57%）**，与 v1770 的结论一致（裁臂收益仍在）。
* 8 条一致性体检（机检）：`(float)` 在**新增行**出现 0 次；`(float)(无符号…)` 0 次；
  `op_host/radius.cpp`、`radius_tiling.h`、`tiling_key_radius.h` 与父包 **md5 相同**。

## 6. 预登记判据（发炮前写死，事后不许改）

发这一炮只为 µs 四格；判据**逐格可分**（c1/c2/c7/c8 各有独立机制，ms 四格必须**一格不动**）：

1. **硬判据（任何一条不成立 ⇒ 本机制判负）**
   * c1、c7、c8 三格 `t/tbest` 不劣化（回退 > +0.05 µs 即判负，c1/c7 的重复性 ±0.05 / c8 ±0.05，见 AGENTS §0.6）。
   * c3/c4/c5/c6 **四格逐格不变**（`SMALL_US == false` 实例未被改到；若任一格动了，说明折叠失败，立即回滚）。
2. **准收益判据**
   * 优化①：c1 或 c7 至少一格 **≤ −0.10 µs**（单发可见的门是 0.05 µs，取 0.10 留裕度）。
   * 优化②：c2 **≤ −0.40 µs** 才算兑现（c2 是窗口计，同码可漂 +18%，< 0.4 µs 读不出来 ⇒ 必须与 c1 同向才认）。
3. **反证条件（写在这里，防止事后编故事）**
   * c2 不动而 c1 也不动 ⇒ 先查 `m(c2)` 是否让每核只跨 1 批（`skipTab` 从未触发）。
   * c1/c7/c8 全部不动 ⇒ 说明"每命中的除法 + 3 条分支"在真机上**不构成可测成本**（与 `v637-gmfloor` 的"算术链 ≈ 0"同向），
     则 `ixi` 这条线（`q-vs` 家族的"少一次 V→S 后处理"）**判负**，不要再往这个方向加变体。
4. **不许当作**"结构地板已被打破"的证据：本包只删后处理，不动"每查询一次 V→S"这个结构（AGENTS §0.1 第 3 条）。

## 7. 风险清单

1. **`Adds<int32_t>` 在 `count` 为 8/16/32 时未单独上机证过**：`v719` 的 `m8` 恒为 8 的倍数，且最小项数未知；
   本包的 count 是 8/16/…/NB/2（全为 2 的幂，≥ 8）。若真机 RE，第一格（c1）就会炸 ⇒ 判据 1 直接兜住。
2. **阶梯式倍增的 RAW**：`Adds` 之后插了 `PipeBarrier<PIPE_V>`（与 `v719` 同形），不依赖"同 pipe 保序"。
   若把这几道屏障删掉，行为未证 —— **别删**。
3. **`skipTab` 依赖"表不会被覆写"**：这条已在 §3 逐点证过；但若**将来**有人在 `RadiusGridScan` 里往 `oIX`/`oIXB` 写东西
   （例如再加一张表复用这两槽），`skipTab` 会静默读到脏表 ⇒ **`oIX`/`oIXB` 从此是"只读区"，动它们必须同时改 `skipTab`**。
4. **`oIX` 从此有语义**：父包注释把它写成"保留的空槽、已无消费者"，本包让它成为 µs 档的 `ixi`。
   ms 档这槽仍是空的（`(void)ixi` 只压 `-Wunused`）⇒ 两档的 UB **内容**不同，但**地址一个字节都没变**。
5. **本包只测了"语义"**，真机耗时未知；`blockDim` 仍是 host 决定的 20 / 40，本包没碰（也不许碰）。

## 8. 复现命令（按序）

```
python -B build\_suite_vec.py     v1785-us4-nodiv-segix
python -B build\_suite_cells.py   v1785-us4-nodiv-segix
python -B build\_suite_seg.py     v1785-us4-nodiv-segix
python -B build\_golden_cmp.py    v940-c2vec v1785-us4-nodiv-segix
python -B build\v1032_pc.py       v1785-us4-nodiv-segix 40
python -B build\hostwin\host_syntax_check.py v1785-us4-nodiv-segix
python -B build\_prefire_check.py ops\radius\v1785-us4-nodiv-segix --parent=ops\radius\v1770-splitkey
python -X utf8 -B build\v1770_splitkey_smallus.py v1785-us4-nodiv-segix 1 40     # 74/74，本包唯一覆盖 µs 档的门
```
