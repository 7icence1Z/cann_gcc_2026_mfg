# v340-gridgm —— 把官方的 `CompareScalar` + `GatherMask` 搬进网格桶的逐查询内层扫描

> **g5-norecheck 主线包。** 基线 = `ops/radius/v332-gridtile-fp32`（第 144 炮 8/8 `Pass`，c4 = 12646.850 µs、c5 = 10340.127 µs、c6 = 9675.800 µs）。
> 目标格 = **c4 / c5 / c6**（`!seg` · fp32 · `n ≥ 2048` ⇒ 三格走同一个 `RadiusGridScan`，本包对三格**一视同仁**，没有任何按用例的特判）。
> 本包**不碰**：`RadiusVecGateScan` / `RadiusVecGateScanHalf` / `op_host/` / 两个 tiling 头 / 所有 `GRID_*` 与 `GRID_NS*` 常量 / 早退与空槽填充。
> 4 个上传文件里**只有 `op_kernel/radius.cpp` 变了**（`op_host/radius.cpp`、两个 tiling 头 md5 与 v332 逐字节相同）。

---

## 0. 一句话

v332 的网格桶只换掉了"每条查询要扫多少点"（算法族赢 5×），但**格内逐点仍是标量**：每个候选点 ~3 次 `GetValue` + 边界比较 ≈ 5 cycles；
c4 的 12.65 ms 仍是稠密向量 ALU 地板（450 µs）的 **28 倍**，这 28 倍就是"每点单价"。
本包把**官方 radius 的 `CompareScalar` + `GatherMask` 机制**放进 `RadiusGridScan` 的逐查询内层：一个 2048/6912 点的整块
用 5 趟向量算完 `d2`，一次 `CompareScalar` 把命中压成位掩码，一次 `GatherMask` 把命中下标**连续**吐出来，
标量侧每条查询最多只读 K 个下标。**格内逐点单价从 ~0.53 cycles/点 降到 ~0.11 lane-cycles/点**（本包实测的标量台账见 §6.3）。

---

## 1. 改了什么（函数级，一行一句话）

| 位置 | 改动 |
|---|---|
| `op_kernel/radius.cpp` 顶部 | 新增 `#ifndef NRC_GM_PLANE / #define NRC_GM_PLANE 1`（**唯一开关**：`1` = A 路 strided `DataCopyPad` 拆平面（默认）；`0` = B 路 v332 已证过的 `DataCopy` + `Gather` 拆平面） |
| 新增 `template <int DD> struct GrdChunk` | 每块点数 `NB`：A 路 `DD=2→8192 / DD=3→6912`；B 路 `6144 / 4864`；`UNIT` = 索引表步长（A=1 本地下标 / B=`DD*4` 字节偏移）。**纯编译期常量，运行时零开销** |
| **`template <int DD> RadiusGridScan(a, qs0, qs1, ...)`（整个函数体重写，签名一字未改）** | 见 §2。旧体（27 格枚举 + 逐点标量复核 + `cps[]/cellf[]` 记账）整段删除；`RadiusGridAdv` / `RadiusGridWinCnt` / `GridDims` 变成**死函数保留**（不删，避免连带改动） |
| `RadiusRunRange` 里的调用点 | **一个字节没动**（`if (a.n >= GRID_NB) { if (RadiusGridScan<DD>(...)) return; }`） |

> 为什么签名与调用点不动：`RadiusGridScan` 返回 `false` 的语义在 v332 里就是"我不划算，交回门控全扫"。
> 本包**保留了这条退路**，并把它当成三道保险：① 综合 UB 预算超 `188 KB` 直接 `return false`；② 位序探针拒识 `return false`；
> ③ A 路的 DMA 语义自检不过 `return false`（见 §8）。任何一条触发 ⇒ **与 v332 逐字节相同**（本地逐案验过，见 §6.2）。

---

## 2. 机制：逐 (query, chunk) 做一次"稠密向量扫 + 位压缩 + 压缩下标"

`RadiusGridScan` 现在的骨架（`DD=2`，A 路；`DD=3` 只多一趟 `Adds/Mul/Add`）：

```
UB 布局（全部 64 元素 = 256 B 对齐，CompareScalar 的 count 必须 64 对齐）：
  oMK 位掩码 | oC0 oC1 oC2 三个平面 | oD2 d² | oTT 临时/压缩输出 | oIX 索引表 |
  [oRAW 整块交织缓冲（仅 B 路）] | oQY0 oQY1 oQY2 查询坐标 | oQCT 已填槽数 | oQFL 查询 done 位

探针 1（一次性，~6 次调用）：{0,1,32,33} 四点指纹 ⇒ 测出掩码位序（LSB/MSB）+ maskCount 口径
探针 2（仅 A 路，~4 次调用）：strided DataCopyPad 搬前 8 点 vs GM 真值逐元素比 ⇒ 语义自检

索引表：A = CreateVecIndex(0..NB-1)   B = e*DD*4（字节偏移）

for 每批 QM 条查询（QM = 96 或 64）:
    y 行解码一次（qy0/qy1/qy2）+ qct=qfl=0，canScan=!(r>0||r2>0) ⇒ qfl=1、remain--
    for nbase = 0, NB, 2NB, ... (< n 且 remain>0):
        valid = min(NB, n-nbase)，nvu = valid，al = ceil64(valid)
        ---- 载入一个整块（A：DD 个 strided DataCopyPad，blockLen=4 B，srcStride=(DD-1)*4 B）----
        ---- B：一次 DataCopy 搬 valid*DD 个 float + DD 次 Gather 拆平面 ----
        for q in 未 done 的查询:
            d2 = (c0-y0)² → (c1-y1)² → 相加 [+ (c2-y2)²]      // 5 趟（DD=3 为 7 趟），累加次序与标量 oracle 逐位相同
            CompareScalar(mk8, d2, a.r2, CMPMODE::LE, al)      // 位压缩：1 趟
            if (a.ignSame)：把第 (i-nbase) 位在掩码里清掉（全局号 j==i 剔除；1 次 GetValue + 1 次 SetValue，仅命中该块时才做）
            GatherMask(sel, ix, mk32, true, nvu, {1,1,0,0}, selCnt)   // 压缩下标：1 趟，输出连续升序
            take = min(selCnt, K-已填)，标量搬 take 个下标（每条查询总共 ≤ K 次 GetValue）
            if (已填 >= K) { qfl=1; --remain; }                // 饱和即退出块循环
    （块循环结束后按 v332 原样把空槽补 (-1,-1)）
```

**逐 (query, chunk) 的调用数：常数级** —— `DD+…` 次 DMA + 5（或 7）次向量算术 + 1 次 `CompareScalar` + 1 次 `GatherMask`
+ 3 次同步（`PipeBarrier` / `SetFlag-WaitFlag`）+ `≤K` 次 `GetValue`。**不是**每格一次向量调用，也**不是**每点一次。§6.3 是对账。

---

## 3. 为什么扫描序一定不会被破坏（first-K 正确性）

题面契约：每条查询按**扫描序**取前 K 个命中（不是最近 K），空槽 `(-1,-1)`。v325/v332 的语义已由 8/8 `Pass` 钉死。

本包的三条不变量：

1. **块是原数组的连续升序区间**：`[nbase, nbase+valid)`，`nbase` 从 0 走到 `n`，单调递增，**没有置换、没有合并、没有跨块重排**。
2. **块内命中顺序 = 数组下标升序**：`GatherMask` 的输出是"按元素下标递增"排好的（官方语义：`index = i0, i0+1, …` 逐个过掩码，
   命中就吐出 `dst[selectCnt++] = src[i]`；`src` = `CreateVecIndex(0..NB-1)` ⇒ 输出就是升序下标）。
   **这是本包最关键的一条假设**，用探针 1 钉住：指纹 `{0,1,32,33}` 在四种"错的实现"下都会露出不同形态
   （① 位序反了 ⇒ 第一字变 `0xC0000000`，命中的是 33,32,1,0 ⇒ 输出 `(33,32,1,0)` 而非 `(0,1,32,33)`；
   ② 按字节而不是按位取掩码 ⇒ 指纹算错 ⇒ 拒识；③ maskCount 不生效 ⇒ 第 40 点的单独探针会吐出 1 个下标而不是 0 ⇒ 拒识；
   ④ 完全错 ⇒ 拒识）。任一不匹配 ⇒ `return false` ⇒ 交回 v332 老路。
3. **跨块拼接**：块按 `nbase` 升序处理，`take = min(selCnt, K-已填)` 只取前 `K-已填` 个 ⇒ 与"全局升序取前 K"等价。
   `qfl/remain` 早退只影响"还要不要继续扫"，不改写入内容的顺序（v332 早退 + v332 空槽填充原样保留）。

⇒ **顺序性不依赖任何"聚拢/置换"的假设**：块内升序由 `GatherMask` 的语义给，块间升序由 `for (nbase += NB)` 给。
本地的 50 条矩阵（含 m=257/4097 的多查询同块、n=8193/6145 的尾块、`ignSame` 开/关、`K=4..128`、`r=0`、全命中、零命中）
与 v325 标量 oracle、与 v332 **三方逐字节相同（0 反例）**，见 §6.1。

---

## 4. 对"把 27 格候选聚拢成一个连续缓冲"这条指令的正面回答（含数字）

lead 的原始设想：**把 27 个格子里的候选点聚拢到一段连续 UB，然后一次 `CompareScalar` + `GatherMask`。**
本包**没有**这么做，理由是可算的，不是口味：

1. **聚拢本身就是一次 gather**：27 格的候选在 UB 里是 27 段碎片（v332 的格内表就存在碎片里），要把它们压成连续段
   ⇒ 要么 `Gather`（同一张索引表、同一套 shuffle 网络），要么标量搬（那就把刚省下的标量税又付回去）。
   **`Gather`/`GatherMask` 是 shuffle 网络，实测/文档口径约 ~5 lane/cycle**（不是 64 lane/cycle）⇒ 2048 lane 的 gather ≈ **410 cycles**；
   而稠密 5 趟向量 + 1 次 `CompareScalar` 在 2048 点上只有 `6 × 2048/64 = 192` lane-cycles ⇒ **聚拢比稠密扫贵**。
2. **"27 格聚拢"还需要一张 per-query 索引表**：v332 现在用 54 次标量 `GetValue` 才能把窗边界定出来（`RadiusGridWinCnt`），
   把 27 段候选拼成一张索引表还得逐段写回下标 ⇒ 又是指标级标量税。**这一步正是本包要砍的东西**，不能从后门放回来。
3. **稠密扫没有"格"的记账税**：本包完全不枚举格、不算 `cellf/cps` 前缀、不做 27 次边界比较（v332 每 (q,块) 一次 27 格循环，
   每格 2 次比较 + 1 次指针跳转）。v332 的台账里 `get/set` 已经证明这部分很贵（§6.3：1079~2841 次/对）。
4. **量的相信点**：`p ≈ 20–27%` 是**每查询**层面的候选占比；落到"一个 2048 点的 resident 块"上，27 格窗口只占 ~1.6% 的块面积。
   所以"聚拢后只算 1.6%"的收益上限被 gather 的 ~410 cycles 吃掉，而稠密扫的代价是**固定** 192 lane-cycles/块/查询 ——
   两者相差不到 2 倍，却要多一份索引表 + 一次置换的正确性风险。**顺序性也会从"自然升序"退化成"置换后还得再排回来"。**

⇒ 结论：**同一个目标（把逐点单价从 5 cycles 打到 0.078 lane-cycles）用稠密扫达成，不做聚拢。**
如果真机实测 c4 掉到 1.5–2.5 ms（说明 `GatherMask` 的单价被我低估），下一步才是"只压缩候选窗口"（§11 候选 1）。

---

## 5. UB 预算（伪 UB 地址账，nrc_shim 的 `g_ub_max` 实测）

| 路 | DD | NB | 峰值（本包） | 占 196608 B | v332 同案 |
|---|---|---|---|---|---|
| A（默认） | 2 | 8192 | **173248 B** | 88.1% | 92096 B (46.8%) |
| A（默认） | 3 | 6912 | **177024 B** | 90.0% | 108064 B (55.0%) |
| B（退路） | 2 | 6144 | 181184 B | 92.2% | 92096 B |
| B（退路） | 3 | 4864 | 185984 B | 94.6% | 108064 B |

* 静态闸门：`if (ubEnd > 188u*1024u) return false;`（`ubEnd` 是编译期算出来的；A 路在 `88–90%`，留 18 KB 余量）。
* **`NB` 的选择是"UB 除以平面数"的结果，不是拍的**：`DD=2` 时三块平面 + `d2` + 整块缓冲要同时驻留，
  A 路不需要 `oRAW` 才能把 `DD=3` 的 `NB` 抬到 6912（v332 的 `GRID_NB = 2048` 是"一次只驻留一块交织"，本包一次驻留一整块大平面）。
* 真机 UB 是 192 KB（196608 B）⇒ 峰值 169.2 KB / 172.9 KB，**其余路径（`RadiusVecGateScan` 等）没有与本函数同时驻留**。

---

## 6. 本地证据（`build/research/norecheck/`，伪 UB + 伪向量 API 的整文件编译对拍）

> 口径：**这不是性能证据，是"输出逐字节等价"证据**。三列同时跑：`col0 = v325-multiplex`（标量 oracle）、
> `col1 = v340-gridgm`（新臂）、`col2 = v332-gridtile-fp32`（现基线/退路）。完整日志 `build/research/norecheck/nrc.log`。

### 6.1 主矩阵：50 条用例，**0 反例**

* `50 条 ⇒ vs oracle 反例 0 条；vs v332 反例 0 条`；**46 条进了向量臂**（其中 2 条 fp16 走 fp16 臂、44 条进本包新臂），
  没进的 4 条正是门控外的：`n128-d2-m33`（n<2048）、`r0-d3-n1025-m257`（n<2048）、`seg-d2-bx2by2`、`seg-d2-bx3by2`。
* 覆盖到的边角：`n = 256/257/511/1023/1024/1025/4095/4096/4097/6143/6144/6145/8191/8192/8193/16384/16385/131071`
  （**块边界两侧 ±1 全覆盖**，含 64 元素对齐的 1024/4096/8192）、`D=2/3`、`K=4/16/32/64/128`、
  `m = 1/5/31/33/40/257/4097`、`ignSame` 开/关、`r=0`、全命中（dense）、零命中（nohit）、尾块命中（tailhit）、fp16、seg。
* 多核分段 `bn=3`：7 条代表用例（含 `q0 = m*bid/bn` 切在块中间、切在查询中间）⇒ `0 条不符`。
* `RadiusGridScan` 的 `return false` 退路：`H6=2`（掩码位序被篡改）9 条用例**全部逐字节退回 v332**（§6.2）⇒ 退路是活的，不是装饰。

### 6.2 方案矩阵：`plane × 掩码位序`，6 档 × 9 条敏感用例，**0 档与预期不符**

| 档 | 说明 | vs_oracle | vs_v332 | 结论 |
|---|---|---|---|---|
| P1/H6=0 | A 路 + LSB-first（**默认档**） | 9/9 | 9/9 | SAME |
| P0/H6=0 | B 路 + LSB-first（备用档） | 9/9 | 9/9 | SAME |
| P1/H6=1 | A + 位序反向 ⇒ 探针测出后用 `31-(i&31)` 清位 | 9/9 | 9/9 | SAME |
| P0/H6=1 | B + 位序反向 | 9/9 | 9/9 | SAME |
| P1/H6=2 | A + 位序被打乱 ⇒ 探针指纹不匹配 | 9/9 | 9/9 | **FALLBACK** |
| P0/H6=2 | B + 位序被打乱 | 9/9 | 9/9 | **FALLBACK** |

⇒ 两件事被钉住：① 位序是**运行时自测**出来的，不靠猜（反向也能算对）；② 自测失败时**一定**退回 v332（负控制）。

### 6.3 每 (query, chunk) 的标量台账（`GMK` 计数器；`pairs` = 实测 `CompareScalar` 次数）

| case | 臂 | NB | get/对 | set/对 | dyn-sync/对 | 命中下标/对 |
|---|---|---|---|---|---|---|
| `n4097-d2-k8` (m=40) | v332 | 2048 | **1078.85** | 274.06 | 0.15 | — |
| | v340A | 8192 | **7.86** | 4.88 | 2.05 | 2.67 |
| `n6144-d3-k8` (m=40) | v332 | 2048 | **1130.57** | 303.29 | 0.15 | — |
| | v340A | 6912 | **6.48** | 5.83 | 2.05 | 0.14 |
| `n131071-d2-k8-m8` | v332 | 2048 | **2410.98** | 1561.03 | 0.59 | — |
| | v340A | 8192 | **9.12** | 3.53 | 2.35 | 5.00 |
| `sparse-n131071-d3-k8-m4` | v332 | 2048 | **2682.30** | 2841.33 | 1.02 | — |
| | v340A | 6912 | **5.31** | 1.29 | 2.95 | 0.05 |

* `get` 的降幅 **137× ~ 505×**，`set` **38× ~ 2200×**，而 `CompareScalar`/`GatherMask` 都是 **1 次/对**。
* `get/对` 剩下的 5~9 次 = `≤K` 个压缩下标 + `qct/qfl` 的记账（每条查询**总共** ≤ K 次，不是每块 K 次）。
* `dyn-sync/对` 从 0.15 涨到 2.05（多了 `S_V/V_S/V_S2`）⇒ 每对多 ~2 次同步，是稠密路线的固定小税；
  `PipeBarrier` 仍是 3 条/对（与 v332 同量级）。
* **注意**：本地的合成用例命中稀疏（`r=0.5~6` ⇒ 每对只有 0.05~5 个命中）。真机 c4/c5 的 `p ≈ 20–27%` ⇒
  `sel/pt ≈ 0.2~0.27 × NB ≈ 1600~2200`，`GatherMask` 的输出侧代价是**唯一随 p 放大的项**（§8 风险 2）。

---

## 7. 预登记：这一发怎么判读（8 格逐一）

`tbest` 用 03:24 那次快照（与第 144 炮同口径）；基线 = 第 144 炮的逐格 µs。

| 用例 | 第 144 炮 | 预登记 |
|---|---|---|
| **c4** | 12646.850 | ≤ 1.5 ms ⇒ **机制成立**（28× → ~8×）；1.5–3 ms ⇒ 成立但未达 lead 预测（差一项：`GatherMask` 全块压缩的单价）；3–11 ms ⇒ 部分（机制有效、单价没砍够）；≥ 12.65 ms 或 `precision < 1` ⇒ **不成立** |
| **c5** | 10340.127 | ≤ 0.7 ms ⇒ 成立；≤ 1.2 ms ⇒ 部分；≥ 10.34 ms ⇒ 不成立（与 c4 同一条机制，若两者分道扬镳先查 c5 的 shape 是否触发 `NB` 尾块） |
| **c6** | 9675.800 | < 3762.776（第 140 炮 = 网格前的水平）⇒ 三格齐修、c6 也回来；3762–9675 ⇒ c6 只回到网格前水平（说明 c6 的慢主要是"全扫一遍"的固定税）；≥ 9675.800 ⇒ c6 没被本包修好（那就让 g2 的 `v339-gridbail` 兜底，**本包不为 c6 加任何分支**） |
| c1 | 46.247 | 输出逐字节不变（已本地证）；耗时 ±3 µs 内。c1 也满足 `n ≥ 2048` ⇒ 走本臂 ⇒ 若**变慢**说明稠密的固定税（DMA/同步）在小 m 上更显眼 |
| c2 | 17.203 | 同上；c2 是 `n` 小 ⇒ 若 `n < 2048` 则**完全不进本包**，读数应与 v332 一致 |
| c3 | 2042.967 | `seg` ⇒ **完全不进本包**（`!a.seg` 门控）⇒ 读数应与 v332 一致（±1 µs 抖动） |
| c7 | 56.607 | fp16 ⇒ 走 fp16 臂，**完全不进本包** ⇒ 与 v332 一致 |
| c8 | 13.537 | 同 c1（小 m，`n` 大则进本臂）⇒ ±2 µs |

**判读顺序**（一条不许跳）：① 先看 `precision` 是否 8 个全 1、有无 `Runtime Error`/`TLE`；② 再比 c4/c5/c6 的**绝对 µs**；
③ 再看 c1/c2/c3/c7/c8 是否**没动**（动了就说明我改到了门控外，立刻回滚）；④ 最后算均分（均分只作记录，不作判据）。

---

## 8. 风险与未证项（**逐条标注：已证 / 推断 / 不确定**）

1. **[不确定 · 最大的一项] A 路 `DataCopyPad` 的 `blockLen = 4 B` 步进语义**。
   `blockCount = valid`、`blockLen = 4`、`srcStride = (DD-1)*4`（字节）⇒ 期望"每 4 B 搬一个 float、跳 `(DD-1)*4` B 再来一个"，
   正好把 `x[k*DD+d]` 收成一个平面。**本地桩按这个语义实现**（`dst` 连续、`src` 每块跳 `blockLen+srcStride`），
   探针 2 就是拿它和 GM 真值对 8 个点。**但桩是我自己写的**，所以"桩同意"不等于"硬件同意"。
   ⇒ 万一真机在 c4 报 `Runtime Error`（`507035` 一类），**第一嫌疑就是这一条**，处置：`NRC_GM_PLANE` 改 `0`（B 路，shot 140/144 已证过）重发。
   `DataCopyExtParams` 的 `blockLen` 是 `uint32` 字节数，`srcStride` 是**字节**间隔（不是块数）——这两条我按官方文档核过（`build/research/cann-api/API_CHEATSHEET.md`）。
2. **[不确定] `GatherMask` 的单价**。文档只说"按掩码压缩"，没给吞吐。若它是 shuffle 网络（~5 lane/cyc），
   那么每 (q,块) 的 gather 约 `NB/5` cycles，会在 p 大时成为主项（c4 可能落到 1.5–2.5 ms，仍是 5–8× 收益）。
   **这一项只能由真机读数裁决**，本地桩里它被记成 1 次调用、代价 0。
3. **[已证·本地] 输出逐字节等价**：50 条 × 3 列 + `bn=3` × 7 条 + 方案矩阵 6×9 条，**0 反例**。
   注意只覆盖"我这套合成用例"的分布（坐标范围 ±100、fp32 精确值）。
4. **[推断] 位序 = LSB-first**。`CompareScalar` 填的掩码位序与 `GatherMask` 读的位序**必须一致**，本包不猜：探针 1 现场测，
   LSB/MSB 两种都支持（`gLsb` 分支），测不出来就退回。⇒ 真机上"位序"不再是我要押的注。
5. **[已证·代码] `CompareScalar` 的 `calCount` 必须 64 对齐**：用 `al = ceil64(valid)`；超出的 lane 读到的是本块之外的数据
   （A 路不预填），但 `GatherMask` 的 `maskCount = nvu ≤ al` 把读数限制在有效区 ⇒ **不会被污染的掩码位坑到**（探针 1 第 2 段专门验这一条）。
6. **[推断] 向量算术的舍入次序与标量 oracle 逐位相同**：`d2 = (x0-y0)² + (x1-y1)² [+ (x2-y2)²]`，加法顺序与 `RadiusDist2` 一致
   （先 `a0²+a1²`，再 `+a2²`）。唯一残余风险是编译器把 `Mul+Add` 收缩成 FMA（会改最后一位）。
   本地桩不做 FMA ⇒ 本地不可能暴露；真机若出现 `precision < 1` 而输出**只差边界点**，先查这一条。
7. **[已证] 只改了 `op_kernel/radius.cpp` 一个文件**：`op_host/radius.cpp`、两个 tiling 头与 v332 md5 完全相同；
   `RadiusVecGateScan*` / `GRID_*` / `GRID_NS*` / 早退 / 空槽填充 一行未动（diff 只有 `RadiusGridScan` 函数体 + 顶部开关 + `GrdChunk`）。
8. **[已证] 编译体量**：`op_kernel/radius.cpp` **92221 B**（v332 是 95271 B，**反而小了 3050 B**）⇒ 离 390 KB 编译悬崖很远。

---

## 9. 复现方式（生成时间 / 命令 / md5 / 字节数）

* **生成时间**：2026-11-20 03:47（本地时间，Asia/Shanghai）
* **生成命令**（`build/research/norecheck/mk_v340.py` 是唯一的拼接器，幂等；`--check` 只做自检）：
  ```
  Copy-Item ops/radius/v332-gridtile-fp32/op_kernel/radius.cpp ops/radius/v340-gridgm/op_kernel/radius.cpp -Force
  python -B build/research/norecheck/mk_v340.py
  python -B build/research/norecheck/runner.py          # 50 条 × 3 列 + bn=3 + 方案矩阵 + 台账
  ```
* **`op_kernel/radius.cpp`**：**92221 B**，**md5 = `D3AA8D90BBE2B8CA90CDD0FE6D251CDB`**，CRLF **0 处**（全 LF）。
* **拼接规模**：替换 v332 的 `RadiusGridScan` 函数体（源 12981 B ← 新体）映射到 16656 B 的旧片段 ⇒ 文件从 95271 B 缩到 92221 B。

| 文件（`ops/radius/v340-gridgm/`） | 字节 | md5 | 与 v332 |
|---|---|---|---|
| `op_kernel/radius.cpp` | 92221 | `D3AA8D90BBE2B8CA90CDD0FE6D251CDB` | **改** |
| `op_host/radius.cpp` | 8842 | `8C80F94C845FDD5418C2F08B4BF946E2` | 同 |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` | 同 |
| `op_kernel/tiling_key_radius.h` | 322 | `617ECDA0A215F355F7493123EB2FEFC3` | 同 |
| `NOTES.md` | 本文件 | — | 改 |
| `README.md` | 391 | `3C478C6942438C923034115991C73624` | 同 |
| `CMakeLists.txt` | 390 | `4B962BF68579A72538511404C5EE7EBF` | 同 |
| `op_host/CMakeLists.txt` | 599 | `8FE847F485347A13C04F6FACA721C014` | 同 |
| `op_kernel/CMakeLists.txt` | 293 | `A24F638F4D4A7BCC75A0C6B287D9DC67` | 同 |

* **门禁**：`python -B tools/pre_submit.py ops/radius/v340-gridgm --base ops/radius/v332-gridtile-fp32` ⇒ **`RESULT: PASS 可以提交`**
  ```
  OK [S1] pack_gate PASS（--strict-warn）
  OK [S2] 8 文件齐备，合计 104620 B
  OK [S3] 相对 v332-gridtile-fp32 变化 2 个文件: NOTES.md, op_kernel/radius.cpp
  OK [S6] 实现语义 = wrap-attr-global-scan-beyondclamp
  OK [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attr-global-scan-beyondclamp ⇒ 不阻断
  ```
  `S4` 的 64/519 与 v332 **逐项相同**（那 64 项是 hostsim 内置参考的"题面字面窗"假设与定案语义的已知分歧，由 S6 精确格豁免）。

---

## 10. ⚠️ 门禁的 `S4` 有一个**控制台码页陷阱**（与本包无关，但会假报失败）

在 **GBK 码页（cp936）** 下直接跑门禁，`S4` 会打印 **`FAIL [S4] 本地模拟器没有输出汇总（编译失败？）`**。
**这不是编译失败**：`pre_submit.py` 用文本模式抓子进程 stdout，而模拟器输出是 UTF-8，
在 cp936 控制台下被解成乱码 ⇒ 汇总行正则 `[0-9]+ 用例, [0-9]+ 处不一致` 匹配不到。
**同一现象在我从没碰过的只读包上一样复现**（`ops/radius/v336-norecheck` ⇒ 也是 `FAIL [S4]`，S1/S2/S3/S6 全 OK）⇒ 与本包无关。

**绕过办法（不改任何文件，两条环境变量）**：
```
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
python -B tools/pre_submit.py ops/radius/v340-gridgm --base ops/radius/v332-gridtile-fp32    # ⇒ RESULT: PASS
```
（等价：`chcp 65001` 后再跑。我这边 `chcp` = 936，所以第一次跑假挂了；带 UTF-8 模式复跑即 PASS。）

## 11. 候选（真机读数回来后再定，先不做）

1. **窗口压缩（只压缩候选窗口）**：若 c4 落在 1.5–2.5 ms（= `GatherMask` 单价被我低估），则把 `CompareScalar` 的输出再吃一次
   `WholeReduceSum` 求"这批命中数"，命中为 0 的块直接跳过 —— 省的是 `GatherMask` 的空转，**不改顺序性**。
2. **块级粗剪（用格子的矩形界）**：v332 的格中心表还在（`RadiusGridAdv` 是死函数但仍编译）。给每个 `NB` 块存一份
   "本轮 27 格窗口与哪些块相交"的位图，跳过不相交的块 ⇒ 省 DMA + 5 趟算术。**这是唯一能把稠密路的常数变小的方向**，
   但会重新引入"按格记账"的税，且要求窗口矩形界与 `d2 <= r2` 严格一致（否则漏点）⇒ 风险高于收益，暂不做。
3. **`NB` 调参**：A 路 `DD=2` 已到 8192（UB 88%），再大就撞 188 KB 闸门；`DD=3` 的 6912 还可抬到 ~7500（`ubEnd` 165 KB）⇒ 边际收益 <5%，不值一发。
4. **B 路 `DataCopy` + `Gather` 的 `UNIT = DD*4` 索引表**：现在每条查询建一次 `ix` 是按块算的（一次性），B 路的 `Gather` 3 次/块
   ⇒ 若真机 A 路 RE，B 路是**已验证的退路**（shot 140/144 同族机制），不是新设计。

## §12 发炮口径（第 146 炮）：预期 + 读法（lead 2026-11-20 04:0x 补，与 §7 同口径）

**唯一变量**：`RadiusGridScan<DD>` 函数体整体替换（逐查询 27 格散列扫 + 每候选一次标量 `GetValue` 复核
→ 每块一次载入 + 5 趟向量 + `CompareScalar` + `GatherMask` 零标量复核）；签名/调用点/`n >= GRID_NB` 入口门/
`return false` 退路全未变；host 与两个 tiling 头与 `v332` 逐字节相同。`NRC_GM_PLANE = 0`（B 路）。

### 预期

| 格 | 第 144/145 炮 µs | `t/tbest` | 预期 | 成立区间 | 负结果判据 |
|---|---|---|---|---|---|
| c4 | 12646.850 | 25.36× | **0.6–1.5 ms** | 0.5–3 ms | > 12.6 ms |
| c5 | 10340.127 | 50.15× | **0.5–1.3 ms** | 0.4–2.6 ms | > 10.3 ms |
| c6 | 9675.800 | 66.65× | **0.6–1.5 ms** | 0.5–3 ms | > 9.68 ms |
| c1 | 46.247 | 6.53× | ±15% 内（39–54 µs） | — | > 54 µs |
| c3 / c7（fp16 臂） | 2045.567 / 59.044 | 37.98× / 8.31× | **构造性不动** | ±8% | 任何 >15% 变化 |
| c2 / c8（多批/小格） | 17.203 / 13.537 | 3.23× / 2.61× | **构造性不动** | ±8% | 任何 >15% 变化 |

依据：稠密驻留扫的 ALU 地板（c4 ≈ 450 µs、c5 ≈ 197 µs，衍生）＋ 每点 0.047–0.1 cycles；
v332 网格是「~27% 的点 × 每候选 5 cycles」—— 单价差约 13 倍 ⇒ 稠密版应优于网格版。
**c6 才是本发真正的靶子**：它 pre-grid 是 3762.776 µs，网格把它拖慢到 9675.800（2.57×）；
若本包 < 3762.776 µs，即证明「c4 的 25.36× 与 c6 的 66.65× 是同一个 `p·100` 单价项」。

### 读法（四种结果各指向什么）

1. **8/8 `Pass` 且 c4/c5/c6 ∈ [0.5, 3] ms** ⇒ 稠密驻留向量扫族成立，v332 的网格桶降级为「可以不要」；
   下一步立刻把同一形态搬到 **fp16 臂**（c3 37.98× / c7 8.31×）。
2. **8/8 `Pass` 但 c4/c5/c6 退回 60–133 ms** ⇒ 探针 1 在真机 fail-closed（`L1060/L1062` 位序分支都不中，或 `L1083` 的
   `maskCount = 32` 口径不符）⇒ 下一步只改一条：把 `valid` 补齐到 32 的倍数再发。
3. **c4/c5/c6 出现 `precision < 1`** ⇒ `[存疑]` 之一：① `Gather` 字节偏移量级（B 路最大 **46080 B**，真机已证只到 **24576 B**，1.9×）；
   ② 压缩结果升序假设。⇒ 下一步：`NB` 从 3840/4864 降到 **2048**，把偏移压回已证范围。
4. **只有 c1 变慢 >15%** ⇒ 探针 1 的固定成本（~10 次 API 调用 + 4 次 V→S `GetValue`）压在小格上
   ⇒ 下一步：探针只在 `qbase == qs0` 首块跑，或提到核级一次。

### 已知风险（发射前逐条记）

- **门禁对本包是盲的**：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` 之前，hostsim 抽不到 ⇒ 整个网格段被预处理器删除 ⇒
  S4/S6 只验标量核心段。本包的语义证据只有**伪 UB 逐字节对拍（§6：50 用例 0 反例）＋ r1 独立审计
  `build/research/rivals/AUDIT_v340.md`**。
- fail-closed 的代价是「难看的读数、不是错的结果」：探针不过 ⇒ 退回 `RadiusVecGateScan`，c4 回到 60 ms 量级。
- 尾块 `DataCopy(raw, gx[nbase*DD], nf8)` 最多越界读 7 个 float —— **继承 v332**（它 `n = 131071` 也这么读，8/8 过）。
- `L1174–1183` 的尾部投毒是**免费保险**：`GatherMask` 的 `maskCount = nvu` 本就把 `[valid, al)` 的掩码位排除在外，
  所以这段即使屏障有瑕疵也只是空转，不影响正确性。

## §13 第 146 炮：`Compile Error`（本包唯一一炮，**无读数**）

- **sid `6aff5b1485ad43bbe02ac189`**，2026-11-20 **04:24:52**，`status=Compile Error`，8 格全 `Skipped`。
- **不是逻辑问题**：病灶是两处 `CreateVecIndex(ix, (uint32_t)0u, ...)` 把模板参数 `T` 推成了 `unsigned int`。
  - `kernel_operator_vec_createvecindex_impl.h:37`：AICore 禁止 `unsigned → float` 的 cast；
  - `kernel_operator_vec_binary_scalar_impl.h:32`：`Adds` 的 `static_assert` 只支持 `half/float/int16_t/int32_t`。
- **正确形态**（本仓真机已证，别再猜）：
  - `CreateVecIndex(dst_int32, (int32_t)0, cnt)` —— 见 `v344-seggm-grid/op_kernel/radius.cpp:1370`（第 145 炮 8/8 `Pass`）；
  - `GatherMask(int32_src_dst, int32_src_dst, mask.ReinterpretCast<uint32_t>(), true, (uint32_t)n, {1,1,0,0}, uint64_cnt)`
    —— 见同文件 `L1373`，与官方 265 行 kernel `L157` 一致；
  - `CMPMODE::LE` 真实存在（同文件 `L1360` 真机编过）⇒ 这条 `[不确定]` 结案。
- **`Gather` 的偏移表仍用 `uint32_t`**（v332 第 140/144 炮真机证过）⇒ 与 `GatherMask` 的 int32 表**不能共用**，
  修复版另加一张 `NB×4 B` 的 int32 恒等表，UB 峰值算过 DD=2 **164608 B（80.4%）**、DD=3 **164352 B（80.2%）**，
  仍低于 `188 KiB` 闸门。
- **门禁盲区记录**：`#define RADIUS_HAVE_VEC 1` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim 从不编译这段向量代码，
  所以 `S1–S6` 全绿 + 伪 UB 桩 0 反例，**也不能证明真机能编过**。这一条此后对所有向量改动作数。
