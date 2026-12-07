# c4 阶段 5 排序：只读诊断报告

**对象**：`ops/radius/v2394-c4stage5/op_kernel/radius.cpp`（341 926 B，6117 行，md5 `4F93B53C030AC77456FF74E3B29E96D3`）
**血统**：`ops/radius/v2335-us4-fma`（340 492 B，6103 行，md5 `6C4387B2B496C7750AF718932CE9B9D9`，已核 = 简报给的 md5）+ 一处插闸。
**只读声明**：本报告没有建包、没跑门禁、没发炮、没 git、没改任何既有文件。唯一新增的两个文件是
`build/c4sort2_REPORT.md`（本文件）与 `build/c4sort2_probe.py`（只读插桩脚本，只 `import laneprobe.patch_shim()`，
`build/laneprobe.py` 一个字节没动）。

## 0. 行号口径（先说清，否则下面全对不上）

v2394 = v2335 + **14 行**（闸的 13 行注释/定义在 L4247–L4259，+1 行 `continue` 在 L4942）。
实测逐字对齐：v2394 **L5339** 的 `for (int32_t t = 0; t < nhx; ++t) {` = v2335 **L5325**。

| 区间 | v2335 行号 = v2394 行号 |
|---|---|
| L4259 之前 | 相同 |
| L4260–L4942 | −13 |
| L4943 之后 | **−14** |

⇒ 下面**一律用 v2394 行号**，需要时在括号里给基线号（`= B5325` 这种）。你在简报里点到的「L5325–5343」正是
基线号 **B5325–B5343 = 我的 L5339–L5357**，指的确实是同一段标量插入排序。

## 1. 一句话结论（先给，依据在 §8）

**不在关键路径上。** c4 的 `spOK` 判定为真（代码 + 插桩双证：1047 格池子全部走整池排序臂），
所以那段标量插入排序在 c4 上**只跑了 11 / 7585 条查询（0.145%）、共 173 个元素**；
c4 真正的「排序」是**每格一次**的 `RadiusSortPoolG`（`j` 升序整池排序，L5119），
其价 ≈ **88–590 cycle/查询（2.2%–14.7% 墙钟，两种 lane 定价下）**，量级 **10²**，不是 10³/10⁴。
墙钟的 85% 在别处：阶段 5/6 的**每批串行链**（L5245 的一次 `PIPE_ALL` V→S、L5255 逐查询标量 GM 存、
L5371–5383 逐查询行 `DataCopyPad`、L5364/L5369/L5384 三道屏障）＋阶段 3/4 —— 见 §8.3。

---

## 2. Q1 —— 那段标量插入排序到底排什么（全源码 + 外层界）

**排的是一个一维 `int32` 键数组，键 = 参考点全局下标 `j`，升序；带 K 槽替换（first-K）；不含距离、不含查询号。**
数组本体在 L5277（= B5263）：`LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];` —— 就是本查询的 **k 槽输出行**。

```cpp
5277:                     LocalTensor<int32_t> rw = u.row32[(uint32_t)(tq * kk8)];
5278:                     const int32_t nhx = (int32_t)nh;
5279:                     int32_t cnt = 0;
...
5335:                     } else {                       // ← !qsArm：标量插入排序臂
5336: #ifdef RADIUS_PROBE
5337:                     if (qsArm) { RadiusProbeHook(4, nhx); }
5338: #endif
5339:                     for (int32_t t = 0; t < nhx; ++t) {
5340:                         const int32_t jj = (int32_t)RadiusBitsToFloat((uint32_t)u.hits.GetValue((uint32_t)t));
5341:                         if (a.ignSame && (int64_t)jj == qi) { continue; }
5342:                         if (cnt >= (int32_t)kk) {
5343:                             if (jj >= rw.GetValue((uint32_t)((int32_t)kk - 1))) { continue; }
5344:                             int32_t p = (int32_t)kk - 1;
5345:                             while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
5346:                                 rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
5347:                                 --p;
5348:                             }
5349:                             rw.SetValue((uint32_t)p, jj);
5350:                         } else {
5351:                             int32_t p = cnt;
5352:                             while (p > 0 && rw.GetValue((uint32_t)(p - 1)) > jj) {
5353:                                 rw.SetValue((uint32_t)p, rw.GetValue((uint32_t)(p - 1)));
5354:                                 --p;
5355:                             }
5356:                             rw.SetValue((uint32_t)p, jj);
5357:                             ++cnt;
5358:                         }
5359:                     }
5360:                     }
5361:                     pCN[(uint32_t)qi] = (float)(int32_t)cnt;
```

**输入从哪来**（这一步是关键，见 Q4 为什么 c4 不走它）：

```cpp
5273:                     GatherMask(u.hits, u.ppj.template ReinterpretCast<int32_t>(),
5274:                                u.msk.template ReinterpretCast<uint32_t>()[(uint32_t)((tq * as) / 32)],
5275:                                true, al, {1, 1, 0, 0}, nh);
5276:                     PipeBarrier<PIPE_ALL>();
```

`u.hits` 里装的是 **`ppj` 的 payload**（`u.ppj` = 池内点的 `j`，由 L3834–3866 的整池排序搬回来的第 4 条腿），
`RadiusBitsToFloat` 只是把压过的分量还原成 `int32` 的 `j`。

**外层循环界**（三层，逐层给）：

```cpp
4941:     for (int32_t c = cB; c < cE; ++c) {                       // 格（每核一段连续格）
4942:                 if (stage5Skip) { continue; }   // [v2394] 阶段 5 空转（配对仪器）
...
5120:                 for (int32_t qp = 0; qp < qn; qp += RadiusCsrUB<DD>::qblk) {    // 查询块，qblk = 128
5150:                 while (q < qm) {                                             // 批
...
5259:                     for (int32_t tq = 0; tq < nb; ++tq) {                    // 批内查询（nb ≤ 16）
...
5339:                     for (int32_t t = 0; t < nhx; ++t) {                      // 本查询的命中
```

**写回**：`pCN[qi] = cnt`（L5361，`pCN` 是 `__gm__ float*`，L4419 ⇒ 这是**逐查询一次标量 GM 存**）→
L5366 `Cast(u.row64(), u.row32, CAST_NONE, nb*kk8)` → L5380–5381
`DataCopyPad(gO1[qi*kk], u.row64()[tq*kk8], {1u, kk8*8, 0u, 0u, 0u})`。
即：这段排序**只产出 out 的第 1 行（`j`）**；`out[0] = i` 在阶段 6 补（L5522 注释、L5523 读回 `gCN`）。

## 3. Q2 —— 每次调用排多少个元素

**检查 `nh` 个元素，维护一个最多 `k` 槽的有序表；不变量 = `min(nh, k)` 个留下。**
**既不是 `k`，也不是 `min(nh,k)`** —— 循环界是 `nhx`：

- L5339 `for (int32_t t = 0; t < nhx; ++t)`
- L5278 `const int32_t nhx = (int32_t)nh;`
- `nh` 的来源 = L5273–5275 `GatherMask(..., al, ... , nh)` 的出参 ⇒ **`nh` = 掩码里置位的个数，界 `nh ≤ al`**（L5275 的 count 参数就是 `al`）。
- `cnt` 封顶在 `kk`（L5342 `if (cnt >= (int32_t)kk)`），`kk = a.k`（L4237），`kk8 = rst`（L4238–4239；c4 的 `k=64` ⇒ `kW=((k&7)!=0)=false` ⇒ `rst=kk=64`）。

⇒ 一次调用的代价是 **O(nh · kk)** 次 UB 标量访问（每次 `GetValue/SetValue` ≈ **7.4 cycle**，`AGENTS.md` §0.7 第 5 条）。
这一段的历史包袱就写在同一处注释里：

```cpp
5007:             // [v2188] 保留 spOK：c3 (al64>=512, qn<8) 实测 qsArmOK=0 导致 62% 查询退回 O(nhx*kk) 标量插入排序；
5008:             //         改为优先走整池排序 + 逐查询 bulk 压实，qsArm 仅在 spOK==false 时兜底。
```

**注意这句说的是 c3，不是 c4** —— 后面 Q4 会证明 c4 的 `al64 ≈ 256 < 512`，连 `qsWant` 的门都进不去。

## 4. Q3 —— 语义上必须吗，还是只是输出布局

**分两问，答案不同。**

**(a) 「选前 K + 按 `j` 升序输出」= 语义必需。** 题面原文（`data/statements.md` raw-LF 行号）：

- L255：「收满 `max_num_neighbors` 个后停止（**first-K 截断**；命中数超过 `max_num_neighbors` 时**按扫描序保留前 K**——不是按距离取最近 K）」
- L256：「查询 `i` 的索引对写入其专属槽位区间 …（**扫描序排列**）」
- L257：未命中槽位填 `(-1, -1)`
- L310：「**禁止事项**：…禁止按距离排序或**改变扫描序输出契约**」

⇒ out 的第 1 行必须在 `j` 维上**升序**、且必须是「`d² ≤ r²` 的候选里 `j` 最小的前 K 个」。
这段标量插入排序**正确地实现了这个语义**（键=`j`，`>` 比较 ⇒ 升序，`cnt>=kk` 时用「比末位小才进」做 first-K 替换）。

**(b) 「必须排这 `nh` 个元素」= 不是语义，是这一条分支的实现选择。** 代码里已经存在一个**不排序命中**的同语义实现：
`spOK` 臂（L5231–5257）先用 `RadiusSortPoolG` 把**整个池**按 `j` 升序排一次（L5119），
于是逐查询只需 `GatherMask` 按掩码压实（L5240–5242）就天然得到「`j` 升序的前 `nh` 个」，
再 `cnt = min(nhx, kk)` 截断（L5250）、`Cast` 补齐 `-1`（L5253）。
**同一个契约，代价从「每查询 O(nh·k) 标量」变成「每格一次整池排序 + 每查询一次向量压实」。**

⇒ 所以：**「输出布局」不是它的性质，「按 `j` 升序 + first-K」才是契约；排序是实现契约的一种手段，不是唯一手段。**
而「按距离排」在代码里**根本不存在**：距离只出现在 L5227 `CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, w)` 做 `d² ≤ r²` 判定，
从未进入任何键。

## 5. Q4 —— c4 走标量插入排序，还是别的向量臂（**只用代码判定**）

### 5.1 `spOK` 的定义式与全部出现位置（grep 全量，共 11 处有效）

```cpp
4994:             bool spOK = useHalo ? true : ((qn >= 2) && (real >= 64) && (al64 <= (int32_t)RadiusCsrUB<DD>::nmax));
4996:             const bool qsWant = (qn < 8) && (al64 >= 512) && (!a.ignSame) && (!useHalo);
4997:             if ((!useHalo) && (spOK || qsWant)) {
4998:                 if (!spTab) {
4999:                     spTab = true;
5001:                     spNmax = RadiusSortCalib<DD>(u, spPbase, u.sramp, u.off8, spLeg96);
5002:                     spCal = (spNmax > 0);
5004:                 spOK = spCal && (al64 <= spNmax);
5006:             const bool qsArm = qsWant && spCal && (spLeg96 != 0);
5010:             RadiusProbeHook(spOK ? 2 : 1, (int32_t)used);
5119:             if (spOK && (!useHalo)) { RadiusSortPoolG<DD>(u, spPbase, al, u.sramp, u.off8); }   // [v2045] 任意长度整池排好
5156:                     if (spOK) {                       // ← 批内一次发完 nb 条 GatherMask
5174:                     if (spOK && a.ignSame) {           // ← 自环剔除靠掩码位翻，不走标量
5231:                     if (spOK) {                        // ← 逐查询分支总闸
```

配套的**每核持久状态**（在格循环外，L4923–4928）：`spTab`（小表已造）、`spCal`（自检通过）、
`spNmax`（自检通过的最大长度，注释写「0 / 256 / 1024」）、`spPbase`、`spLeg96`。
`spOK` 本身是**每格局部变量**（L4994 在 `for c` 内声明），每格重算。

### 5.2 c4 逐项代入（`DD=2, FP16=false`）

| 项 | 代码位置 | c4 的取值 | 结论 |
|---|---|---|---|
| `useHalo` | L4277 `bool haloG = false;` → L4511–4517 | `false` | 走 L4994 的右支 |
| `qn >= 2` | L4994 | 本地 c4 形状实测 `nb` 均值 **7.13**（§7），`qn ≥ nb` | **真** |
| `real >= 64` | L4994 | 池长均值 **245.5**（§7 实测 `alsum/cells`），c4aos 独立读数 **245.3** | **真** |
| `al64 <= nmax` | L4994，`nmax=(DD==2)?1024:1728`（L3621） | `al64=(used+63)&~63`（L4992）均值 ≈ 256 | **真** |
| `spCal` | L5001–5004，`RadiusSortCalib` L3870–3913；DD=2 走 96/1024 两腿，成功返回 `nmax` | 40/40 核自检通过（`calib=40`、`spcal` 探针，§7） | **真** |
| `al64 <= spNmax` | L5004 | `spNmax=1024` ≥ 256 | **真** |
| `qsWant` | L4996，要求 `al64 >= 512` | c4 的 `al64 ≈ 256 < 512` | **假** |

⇒ **c4 的 `spOK` = 真**，`qsArm = qsWant && … = 假`。因此 c4 的可执行路径是
**L5156 `if (spOK)` 的批量臂**（`GatherMask` 一次发完 + 一次 V→S + `cnt=min(nhx,kk)`），
**`L5335 else` 那段标量插入排序对 c4 不可达**（它需要 `spOK==false`）。

**⚠️ 这条与「`spOK` 打开时 c4 不在标量插入排序上」这条旧结论恰好一致 —— 但旧结论的**前提**才是要害：
`spOK` 的第一项是 `qn >= 2`，而 `qn` = 本核在本格里的查询数。作者自己在 L4298–4302 记了 c3 的反例：

```cpp
4299:             //     ① 逐格 3×3 邻域池只有 ~144 lane（远小于 k 的 9 倍），第 5 阶段逐格固定开销（池装填 +
4300:             //        40 行直方图 + 排池/取数）被摊到很少的点上；
4301:             //     ② 每核 ~26 个实格、每格只有 ~1.2 条查询 ⇒ `qn >= 2` 不成立 ⇒ **批量 `GatherMask` 与整池排序
4302:             //        (`spOK`) 恒不触发**，逐查询路径的固定开销再乘 26；
```

⇒ 能不能开 `spOK` 由「每格查询数 ≥ 2」决定，而它等于 `m / (40 核 × ~26 格) ≈ m / 1040`。
**翻转点 ≈ `m ≳ 2100`**。本报告**不引用任何 `m(c4)` 的具体值**（按简报要求已撤回）；
我只说：本地 c4 形状 `qn = 7.13 ⇒ spOK 开`，而判题机上是否开，等价于 `m(c4) ≳ 2100` 是否成立 ——
**这一条我给不出（也被告知不许给）判据**。唯一的判题机侧线索是：`nb` 的探针 L5156–5157 位于 `if (spOK)` 体内，
c4aos 若从该探针读到过 `nb = 7.13 / B = 1064`，那这条读数本身就证明 `spOK` 在判题机上开过。
**这一步我无法从本仓代码判定，标 `[未决]`。**

### 5.3 插桩实测（比我兜圈子更直接，见 §7）

`build/c4sort2_probe.py` 在四个落点上数了**真执行次数**：

```
cells=1058  spok=1047  poolg=1047  qsarm=0  scalq=11  scalelem=173  gmsk=7215
```

- `cells`（进入 `if (real>0 && al64<=pcap)` 的（核,格）数）= 1058；其中 **1047 格 `spOK` 为真**，池子也真的排了 1047 次。
- **`scalq` = 标量插入排序被进入的查询数 = 11**（= 那些 `qn==1` 的边界格，`qn>=2` 不成立 ⇒ `spOK` 假 ⇒ 且 `qsWant` 也假
  ⇒ 掉进 L5335）；**`scalelem` = 它扫过的元素数 = 173**。
- 输出文件独立复核：全部 7585 条查询的 Σnh = **123 986**；其中 `spOK` 臂内数到的 Σnh = **123 813**；
  差 **173** = 那 11 条标量路查询的命中总和 —— 与 `scalelem` 逐位吻合。

⇒ **c4：99.855% 的查询在向量臂上，0.145% 在标量插入排序上，标量侧总共碰了 173 个元素。**

## 6. Q5 —— `nh` 的上界与典型值、`k` 在哪里参与

**链（一行一行给）：**

```
5227: CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);        // 掩码，长度 w = nb*as
5240: GatherMask(ddI[tq*as], u.ppj.ReinterpretCast<int32_t>(),
5241:            u.msk.ReinterpretCast<uint32_t>()[(tq*as)/32],
5242:            true, (uint32_t)al, {1, 1, 0, 0}, nhv[tq]);             // ← count = al，出参 nhv[tq]
5245: PipeBarrier<PIPE_ALL>();            // 整个批一次 V→S：nhv[] 全部可见
5249: const int32_t nhx = (int32_t)nhv[tq];
5250: const int32_t cnt = (nhx < (int32_t)kk) ? nhx : (int32_t)kk;      // ← k 在这里第一次参与
5251: const int32_t nc8 = (cnt + 7) & ~7;
5253: Cast(rw, u.dd[tq*as], RoundMode::CAST_NONE, (uint32_t)nc8);      // 只搬 cnt 个（8 对齐）
```

- **上界**：`GatherMask` 的 count 参数是 `al`（L5242）⇒ **`nh ≤ al`**。
  `al = al64 = (used+63)&~63`（L4992），而进入本分支的前提是 `al64 ≤ nmax`（L4994）与 `al64 ≤ pcap`（L4993）；
  `nmax(DD=2)=1024`（L3621）、`pcap(DD=2)=4096`（L3618）⇒ **c4 上 `nh ≤ al ≤ 1024`，硬天花板 `pcap = 4096`。**
- **典型值**：本地 c4 形状实测（§7）**均值 16.35、中位 16、p95 23、max 32，无零命中**；
  命中率 = 16.35 / 245.5 = **6.7%**。
  判题口径的密度前提是 10–20%（`AGENTS.md` §0.0「判题数据是稀疏的（命中率 10~20%）」）
  ⇒ 同 `al≈245` 下判题典型值应在 **25–50**，量级 `10^1`。**这一行是外推，标 `[推断]`。**
- **`k` 参与的位置**：① L5250 `cnt=min(nhx,kk)`（截断）；② L5248 行偏移 `tq*kk8`；③ L5366 `Cast(..., nb*kk8)`；
  ④ L5380 行写 `{1u, kk8*8, …}`（512 B/查询）；⑤ 回退臂里 L5286–5287 `pad8=(nhx+7)&~7`、`cnt=min(nhx,kk)`。
  **`k` 不参与 `GatherMask`**（它按 `al` 压实全池）—— 这正是本臂的要点。
- **`nhx` 与池长的比例决定了 `-1` 填充量**：`nc8` 只搬 `cnt` 个，但 L5229 `Duplicate(u.row32, -1, nb*kk8)`
  预填整批 `nb*k` 槽，L5366 把 `nb*kk8` 个 int32 全部加宽落盘 ⇒ 未满槽天然是 `-1`。

## 7. Q6 —— 执行次数（按查询 / 批 / 命中 / 格）

嵌套五层，**执行次数全部实测**（`build/c4sort2_probe.py`，本地 c4 形状 `n=24025, m=7585, k=64, D=2, f32`）：

| 层 | 行号 | 次数 | 备注 |
|---|---|---|---|
| 格 | L4941 `for (int32_t c = cB; c < cE; ++c) {` | **1058** 次（40 核合计，≈26.5/核） | `cells` 探针 |
| 查询块 | L5120 `for (int32_t qp = 0; qp < qn; qp += qblk)` | = 批数（`qn ≤ 128`） | `qblk=128` |
| 批 | L5150 `while (q < qm) {` | **1064** 次 | `batches` 探针 = c4aos 的 `B=1064` 逐位吻合 |
| 批内查询 | L5259 `for (int32_t tq = 0; tq < nb; ++tq) {` | **7585** 次（Σnb，均值 7.13） | `nbsum` 探针 |
| 本查询命中 | L5339 `for (int32_t t = 0; t < nhx; ++t) {` | **173** 次（仅那 11 条标量查询） | `scalelem` 探针 |

- **整池排序 `RadiusSortPoolG`（L5119）：1058 格里 1047 格真跑 ⇒ 1047 次，≈26.2 次/核。**
  指令面三重对账：`Sort32x4` 实测 **1167** = 1047 + 120，120 = 40 核 × 3 条自检腿（256 / 96 / 1024）**精确整除**；
  `MrgSort` 实测 **3721** ≈ 1047 × 3 + ~600（`al≈245 ⇒ nb=8 ⇒ 4 路归并树 2+1 次`；零头 = 40 核自检腿，量级对得上，不到个位）；
  `Gather` 实测 **5148** ÷ 1047 ≈ 4.9，池排序的 4 条腿占 4188，余 960 = 24/核。
  ⇒ 「1047 次池排序」能解释掉排序的**全部**指令面，没有第二条排序在跑。
- **标量插入排序：11 次**（不是 7585 次，也不是 0 次）。
- **`qsArm` 96-lane 小排序：0 次**（`qsq=0`，`qsarm=0`）—— c4 的 `al64 < 512`，`qsWant` 恒假。
- 逐查询的向量压实 `GatherMask`：**7585 次**（每查询 1 次，L5240）。

## 8. Q7 —— `build/laneprobe.py` 只读交叉验证（数值逐字摘录，排版压缩）

### 8.1 基线包 `v2335-us4-fma`（= v2394 去掉闸的那一份）

```
case c4-n24025-m7585-k64-f32  PASS  lane=28919700  vec=43150  lane/vec=670.2  lane/n=1203.73  lane/(q*n)=0.1587
[LOCAL COUNT] csrok=40 csrno=0 nbatch=None poolg=1047 spok=1047 dc=139027 gmsk=5901
op 合计 73428（全局 40 核）：Adds 27391(37.3%) Add 9998 Duplicate 7871 GatherMask 7585(10.3%)
                            Gather 5148 MrgSort 3721 Mul 2368 Muls 2334 Sub 1607 Maxs 1527 Mins 1527
                            Sort32x4 1167 CmpScalar 1064 Cast 120
[标量账] gl=2307444 get=1076575 set=980825 dcCalls=552  ⇒ 每核 get+set=51435（380619 cycle @7.4），扣 Gather 后 −6251
=> 每核 lane=722992 指令=1079；lane*0.156=112787 cycle vs 实测 763875 cycle/核 ⇒ 向量占 14.8%；每指令 708.1 cycle
```

### 8.2 闸包 `v2394-c4stage5`（现状）

```
case c4  FAIL  lane=7816084  vec=11607
[LOCAL COUNT] csrok=40 poolg=0 spok=0 dc=126537 gmsk=0
op 表里**没有** GatherMask / MrgSort / Sort32x4 / CmpScalar（Adds 8040 Add 4920 Duplicate 1522 Gather 960 Sub 560 Maxs 480 Mins 480 Muls 240 Mul 240）
DIFF q0[s0] got(-1,424242) gold(0,800)；q0[s1] gold(0,934) …
```

⇒ 阶段 5+6 = **28 919 700 − 7 816 084 = 21 103 616 lane = c4 lane 总量的 73.0%**（指令 43 150 − 11 607 = 31 543 = 73.1%）。
**这个包对 c4 是纯仪器**：`stage5Skip`（L4259）在 c4 的 `n` 窗口内为真，L4942 直接 `continue`，
所以它的 c4 输出**必然**错（如上 DIFF），它的用途只是 `T_stage56 = T_base − T_2394`。

### 8.3 我新增的分支计数（`build/c4sort2_probe.py`，只 import `laneprobe.patch_shim()`）

```
pkg=v2335-us4-fma case=c4-n24025-m7585-k64-f32 ok=PASS lane=28919700 vec=47767
[SORT2] cells=1058 alsum=259712 okq=7574 oknh=123813 batches=1064 nbsum=7585
        scalq=11 scalelem=173 qsq=0 spok=1047 poolg=1047 qsarm=0 gmsk=7215 dc=139489 csrok=40 csrno=0
        mean_al=245.5  mean_nb=7.13  mean_nh(spOK)=16.3
```

四个独立量与外部读数逐位对齐：`mean_al=245.5` ↔ c4aos 的 **245.3**；`mean_nb=7.13` ↔ **7.13**；
`batches=1064` ↔ **B=1064**；`nbsum=7585` ↔ 「Σnb = m 逐位吻合」。

## 9. 结论与算式（每个假设都标来源）

### 9.1 排序的价

**假设 A**：每查询墙钟 = `422 µs × 1800 cycle/µs ÷ (1064 批 × 7.13 查询/批)` = **4 006 cycle/查询**。
（422 µs = 简报给的判题 c4；1800 cycle/µs = `laneprobe.py` 里 `us*1800` 的换算；`1064`、`7.13` = c4aos 判题机直读。
**不写 `m` 的具体值**，分母只用「批数 × 每批查询数」。）

**假设 B（池排序的 lane 量）**：`al≈245.5`，`nb=ceil(245.5/32)=8`。
`RadiusSortPoolG`（L3837–3866，DD=2）逐 op 数 = `Muls+Maxs+Mins+Muls+Sub` 5×245.5
+ `Sort32`(8 reps) 256 + `MrgSort` 3×128 + `Gather/Add×2`(hits) 735 + 3×(Gather+Adds) 1 470 ≈ **4 070 lane/次**。

| 量 | 值 | 算式 |
|---|---|---|
| 池排序 lane 总量 | **4.26 M** | 4 070 × 1047 |
| 占 c4 lane 总量 | **14.7 %** | 4.26 M / 28.92 M（与定价无关，这条是硬的） |
| 占阶段 5+6 lane | 20.2 % | 4.26 M / 21.10 M |
| 每查询 lane | **562** | 4.26 M / 7585 |
| 每查询 cycle（0.156 定价） | **≈ 88**（2.2 %） | 562 × 0.156（`AGENTS.md` §0.2「有效价 0.156 cycle/lane」） |
| 每查询 cycle（本形状自洽价 1.05） | **≈ 590**（14.7 %） | 562 × (4 006 / 3 813)，见 9.2 |
| 标量插入排序 | **≈ 0** | 11 查询 × 173 元素 × ~3 次 UB 标量访问 ≈ 1.7 k cycle **全局**（40 核合计），可忽略 |

⇒ **量级 `10²` cycle/查询，不是 `10³`/`10⁴`，不构成关键路径。**
**但 2.2 % 与 14.7 % 差 6.7 倍，是两个互斥的定价，我不裁决**（见 §10 第 3 条）。

### 9.2 关键路径在哪（行号）

**先给一条硬事实：c4 每查询只有 3 813 lane（28.92 M / 7 585），而墙钟 4 006 cycle/查询 ——
1 079 条向量指令/核、`每指令 708 cycle`（laneprobe 实测）。向量流水 85% 的时间在等，不是在算。**

阶段 5 热循环里，每批/每查询的**串行（非 lane）**链就这几条，逐条给行号：

| 串行点 | 行号 | 每次代价 / 频次 |
|---|---|---|
| 整批一次 V→S（`nhv[]` 回读） | **L5245 `PipeBarrier<PIPE_ALL>()`** | 1 / 批（1064 次） |
| 逐查询 `qif` UB 标量读（本批 + 写回批） | L5247、L5372 `u.qif.GetValue(q+tq)` | 2 / 查询（≈7.4 cycle） |
| 逐查询 `pCN` **标量 GM 存** | **L5255 `pCN[qi] = (float)cnt`**（`pCN` = `__gm__ float*`，L4419） | 1 / 查询（≈73 cycle，`OPLAW.md` §2） |
| 批末 V→S→写回整批 `Cast` | L5364 `PipeBarrier<PIPE_ALL>` / L5366 `Cast` / L5369–5370 `V_MTE3` | 1 / 批 |
| **逐查询一行 `DataCopyPad`（512 B）+ 批末 MTE3→V** | **L5380–5381**，屏障 L5384–5385 | 1 / 查询 |
| 池 4 条腿 DMA + `PIPE_ALL` | L5106–5117、L5118 | 1 / 格 |

**用算术把这些串行点封顶**：73 + 2×7.4 + (1/7.13)×(V→S + Cast + 屏障) ≈ **90–150 cycle/查询** ⇒ **2–4 %**。
⇒ **它们单独也解释不了 85 %。** 所以剩下的大头只可能在两处，而**我无法只从静态代码区分**：

1. **阶段 3/4**（40 行直方图 + 前缀 + 格表；`RADIUS_PROBE` 的 hook 1/2 都在格循环里）—— 标量读多、无向量；
2. **阶段 5/6 的 DMA 与屏障总量**（`dc=139 489` 次/40 核 = **3 487 次 DMA/核**，而其中行写只有 189 次/核 ⇒ 3 298 次/核是阶段 3/4 的表与池装填）。

**判据（现成的、只差一炮）：`T_base − T_2394` = 阶段 5+6 的真实墙钟份额。**
这正是 v2394 这发闸的设计目的（L4247–4258 的注释自述：`T_hist = T_2394 − T_2393；T_stage56 = T_base − T_2394`），
**它从没发过** ⇒ 60–80 % 那段里「阶段 5/6 占多少、阶段 3/4 占多少」现在**没有读数**。
简报里的 `v2396-histrep`（复跑整遍直方图免费）只证明「向量流水有空槽」，不能分离这两块。

## 10. 我做不到 / 不敢说的话（失败的边界比编造有用）

1. **`m(c4)` 给不出**，按简报要求本报告不引用任何具体值。它对结论的影响是**唯一的翻转点**：
   `spOK` 的第一项是 `qn >= 2`（L4994），`qn ≈ m / 1040` ⇒ **`m ≲ 2100` 时大批格子的 `qn == 1`，
   c4 会整格掉进 L5335 的标量插入排序**（`al64≈256 < 512` ⇒ `qsArm` 兜不住）。
   本地 7585 的 fixture 上是 11/7585，**判题机上是不是这个比例，我没有判据**。
2. **判题机上 `spOK` 到底开不开**：只有一条间接线索（`nb` 探针 L5156 在 `if (spOK)` 体内），
   若 c4aos 的 `nb=7.13 / B=1064` 出自该探针，则开；**否则不成立**。标 `[未决]`。
3. **两种 lane 定价冲突，我没裁决**：`AGENTS.md` §0.2 写「有效价 0.156 cycle/lane」（⇒ 向量占 14.8 %），
   而 c4 自己的读数 3 813 lane/查询 ↔ 4 006 cycle/查询 ⇒ **1.05 cycle/lane**（差 6.7 倍）。
   同一份 laneprobe 输出里两个数都印了（`lane*0.156 = 112 787` vs `实测 763 875`）。
   **这可能是全仓一个口径盲点，建议 lead 单独核一次**；本报告的排序价因此给了区间（88–590）。
4. **阶段 5/6 与阶段 3/4 的墙钟拆分没有读数**（v2394 未发）。§9.2 列的是「阶段 5 热循环里唯一的串行点」，
   是**穷举**而非**定量**；我不能说「关键路径就是 L5255 那一存」。
5. **`stage5Skip` 的窗口依赖 `n` 而 `n(c4)` 未测**（我只有简报给的 24025 这个工作值）；本报告所有 lane 数字
   都来自**本地 fixture**（同一形状参数），不是判题机插桩 —— 判题机只会回 µs，不回 lane。
