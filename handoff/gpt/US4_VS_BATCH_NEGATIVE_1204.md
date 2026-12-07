# µs 四格「V→S 每查询 → 每批」第一阶段（只读）结论

> 委托：`AGENTS.md §0.1` 末段「能不能把 V→S 从每查询一次降到每批一次」（`q-vs`，已立项；`qvs`/`qvs2`/`perhit`/`redund` 四发均失败）。
> 本次**只读**核对母本 `ops/radius/v2335-us4-fma/op_kernel/radius.cpp`（6102 行，340492 B）。
> **未建包、未发炮、未 git、未改任何既有文件。**
> 全部结论为**静态读码 + 账**；本机无 NPU ⇒ 任何时间量都标 `[UNVERIFIED]`。

---

## 0. 结论先行（TL;DR，五条）

1. **委托前提有一半不成立：c1 / c8 的 V→S 已经是 0，不是「每查询一次」。**
   c1 走 `RadiusSmallDirect`（L2302 起），它的压实段 `GatherMask` 的计数出参是**故意不读**的
   —— 源码 L2691 原注释：`uint64_t selv = 0;  // 只作 GatherMask 的引用左值，**永不读**`。
   ⇒ 「把 V→S 从每查询降到每批」在 c1 上**没有对象可降**（0 → 0），
   预登记判据里「c1 必须 ≤ −5 %」这一半**在结构上不可能由本方向兑现**。
2. **µs 四格真正剩下的 V→S 只有一处：`RadiusGridScan` 的 L1543 `int64_t nh = (int64_t)selv4[t];`**
   （每（查询 × 点块）1 次），它服务 c7（`RadiusGridScan<3,true>`）与 c2（`RadiusSegVec → RadiusGridScan<2,false>`）。
   而它**已经按批摊过一次**：同一个 `V_S`（L1539-1540）覆盖 `na ≤ tbMax = min(4096/al, 2) = 2` 条查询。
3. **这一处能「挪到批级」的唯一办法是取消它，不是挪它**：不再需要「本块命中数」这个标量，
   改成**直接走掩码字**（`RadiusF2Ctz` 同族，v653-bitscan 已判 LSB-first）。语义可证不变，见 §3.2。
4. **但预算算术判死它**：`c1` 的整个机身只有 **0.699 µs**、`c7` 只有 **0.706 µs**，而判据要 **0.35 µs**（−5 %）
   ⇒ 需要在 c1/c7 上**删掉机身的 51 %**，在 c2 上**删掉 165 %（不可能）**。
   而 L1543 那一处是 0.7 µs 机身里 **1 条 `GatherMask`(2048 lane) + 1 次短停**，量级 ≤0.1 µs `[UNVERIFIED]`。
   ⇒ **判据未跑先知不中**；按「先证后建」，**停在第一阶段，不建包**（卡点逐条写在 §5）。
5. **顺带把上一轮的否证收尾**：追加游标形态已由 lead 定性为 `v838` 复现（`AGENTS.md §0.7 (d)`，
   判题 −8.4 µs），我这边读码独立印证：母本写回本身就是 `v626-vecfill` 形态
   （预填 + 压实到前段 + 常量长度 `DataCopyPad`，L2681/L2692-2694/L2699 + L2896-2897），**没有可换的余额**。

---

## 1. Q1 —— µs 四格每查询到底有几次 V→S（逐处，带原文）

**统计口径**：`GetValue` 读**向量刚写的 UB**（需 `V_S`）、`GatherMask` 计数出参标量回读、
`SetValue` 到 GM、`SetFlag/WaitFlag<HardEvent::V_S>` 各算一处。

### 1.1 c1 = `RadiusSmallDirect<3,false>`（k=32 ⇒ `kk8 == kk`，全行分支）

| # | 位置 | 原文 | 每谁一次 | V→S？ |
|---|---|---|---|---|
| — | L2681 | `Duplicate(tmpf[t * asw], -1.0f, kk8i);   // 尾部空槽 -1` | 每查询（kk8=32 lane） | 否（V 自己） |
| — | L2691 | `uint64_t selv = 0;                       // 只作 GatherMask 的引用左值，**永不读**` | 每查询 | **否（关键）** |
| — | L2692-2694 | `GatherMask(tmpf[t*asw].ReinterpretCast<int32_t>(), ixf.ReinterpretCast<int32_t>(), mk8U[mOff], true, nvu, {1,1,0,0}, selv);` | 每查询（nvu=2048 lane） | 否（`selv` 弃读 ⇒ 无短停） |
| — | L2699 | `Adds(cS[rowOff], tmpf[t * asw], 0.0f, kk8i);      // 发布前 kk8 个浮点点号（纯拷贝）` | 每查询（32 lane） | 否 |
| — | L2886-2889 | `uint64_t sv0 = 0; uint64_t sv1 = 0; GatherMask(pk32, o0i, mkpu, true, tot8, ..., sv0); GatherMask(pk32b, o1i, mkpu, true, tot8, ..., sv1);` | **每块** 2 次 | 否（`sv0/sv1` 同样弃读） |
| — | L2905-2912 | `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0); … p0[s] = (int64_t)o0i.GetValue(...); p1[s] = (int64_t)o1i.GetValue(...);` | **每块 1 次**，且仅在 `if (gdma < gtot)`（L2901）即 **`kk & 7 != 0`** 时 | **是（1 次/块）** |
| — | L2896-2897 | `DataCopyPad(g0, o0l, {1, (uint32_t)(gdma * 8), 0, 0, 0});` ×2 | 每块 2 笔 | 否（V_MTE3 已在 L2894-2895） |

**⇒ c1：每查询 0 次 V→S；每块 0 次**（`kk=32` ⇒ `kk8==kk` ⇒ `gdma==gtot` ⇒ L2901 的尾段不执行）。
L2905 那一次是全文件在 c1 形状下唯一可能的 V→S，且它按**块**计、与查询数无关。

逐查询向量工作量（这是真成本）：`CompareScalar` 已按批（L2665，`tl = rem*as` 一次）+ 每查询
`Adds×2 + Mul + MulAddDst + MulAddDst`（L2634-2644，DD=3）+ `Duplicate`(32) + `GatherMask`(2048) + `Adds`(32)
= **≈8 条 2048-lane 级 op/查询**。

### 1.2 c8 = `RadiusSmallDirect<2,true>`（`bx==1` 过 L2330 入口闸；`kk&7` 由形状定）
同上，唯一差别：若 `kk & 7 != 0` ⇒ L2901 的标量尾**每块**执行一次（`V_S` 1 次 + ≤3 个槽位的 GM 标量存
`p0[s] = (int64_t)o0i.GetValue(...)`，L2910-2911）。
**⇒ c8：每查询 0 次 V→S；命中行写回 0 次逐命中 V→S。**

### 1.3 c7 = `RadiusGridScan<3,true>`（n=2157 > 2048 ⇒ `RadiusSmallDirect` 入口闸 L2332 `n>2048` 驳回）

| # | 位置 | 原文 | 每谁一次 | V→S？ |
|---|---|---|---|---|
| ① | L1535-1536 | `GatherMask(selt, ix.ReinterpretCast<int32_t>(), mkt, true, nvu, {1, 1, 0, 0}, selv4[t]);` | 每（查询, 点块） | 否（产计数） |
| ② | L1539-1540 | `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);` | **每 `na` 条查询 1 次**（`na ≤ tbMax = 2`，L1488-1489） | 短停 |
| ③ | **L1543** | `int64_t nh = (int64_t)selv4[t];` | **每（查询, 点块）1 次** | **是 ← 唯一一处** |
| ④ | L1553-1569 | `while (r < nh && pos < end) { if (((uint32_t)r & 1u) == 0u) { curw = (uint64_t)sel2.GetValue(...); } … if (okc) { poolc.SetValue((uint32_t)pos, (int32_t)(nbase + (int64_t)li)); ++pos; } ++r; }` | 每命中 ≤`end` 次 | 否（UB 标量读写 7.4 cycle，S 段内） |
| ⑤ | L1572-1574 | `jm.SetValue(...)` | 每（查询, 点块） | 否（UB 标量存） |
| ⑥ | L1591-1592 | `SetFlag<HardEvent::S_V>(0); WaitFlag<HardEvent::S_V>(0);` | 每点块 | 否（S→V 反向） |
| ⑦ | L1612/1615/1622 | `uint64_t rsv = 0ull; … GatherMask(jseq, poolq, jmq, true, PST, ..., rsv); … GatherMask(iseq, jseq, jmq, true, PST, ..., rsv);` | 每查询（段末） | 否（`rsv` 弃读） |
| ⑧ | L1627-1628 | `SetFlag<HardEvent::V_S>(0); WaitFlag<HardEvent::V_S>(0);` | **每查询段 1 次** | 短停（与查询数**无关**） |
| ⑨ | L1630-1631 | `SetFlag<HardEvent::S_MTE3>(0); WaitFlag<HardEvent::S_MTE3>(0);` | 每段 | 否（S→MTE3） |

**⇒ c7：每查询 1 次 V→S（③），且短停已按 `na=2` 摊（②）**；
`GatherMask` 计数出参 ⑦ 与点块级 ⑧ 都已经是「每段一次」，与查询数无关。
c7 每核查询数 ≈ `m/bn = 77/20 ≈ 4`，点块数 `ceil(2157/2048) = 2`，但一旦 `cntA[qq] >= kk`（L1570-1571, L1496）
第二块整条跳过 ⇒ **实测应为 ≈1 次/查询**，全核 ≈4 次。

### 1.4 c2 = `RadiusRunSegVec<2,false>`（L3509-3510）→ 逐批回 `RadiusGridScan<2,false>`（L2940）
与 c7 同构（n=1793 ⇒ 单点块）；差：走 `RadiusChainBatch<float>`（L1523）而非 half 支，`hfastRun` 为假。
**⇒ c2：每查询 1 次 V→S（同一行 L1543）。**

### 1.5 汇总表

| 格 | 臂 | V→S / 查询 | V→S / 块 | V→S / 段 | 机身（实测减地板） |
|---|---|---|---|---|---|
| c1 | `RadiusSmallDirect<3,false>` | **0** | 0 | — | 0.699 µs |
| c2 | `RadiusGridScan<2,false>`（经 SegVec） | **1** | 0 | 1 | 0.212 µs |
| c7 | `RadiusGridScan<3,true>` | **1** | 0 | 1 | 0.706 µs |
| c8 | `RadiusSmallDirect<2,true>` | **0** | 0 或 1（`kk&7!=0`） | — | 0.446 µs |

> 臂归属依据：L3496 `if constexpr (SMALL_US) { if (RadiusSmallDirect<DD,FP16>(…)) return; }`；
> `RadiusSmallDirect` 入口闸 L2330-2333（`n∈[64,2048]`、`kk∈(0,64]`）+ L2337-2350（`kk8==kk` 时要求 `nq ≤ 16`；
> `(kk&7)==0 && fastW`）；c7 `n=2157` 被 L2332 挡掉 ⇒ 落到 L3525 `RadiusGridScan<3,true>`。

---

## 2. Q2 —— 哪些在原理上可以挪到批级（逐条）

**(a) L1543 `nh = selv4[t]`：只能「取消」，不能「挪」。**
它是**每条查询各自的值**（本块内该查询的命中数），作为 L1553 循环上界使用，天然一查询一个标量。
「挪到批级」的唯一合法含义是：**批级一次读、查询各自用**——但那要求把 N 个计数**装进一个向量**再整体处理，
而 `GatherMask` 的计数出参是**标量引用**（`uint64_t&`），语言层就没有张量形态
（`AGENTS.md §0.5 第 5 条`：tensor-count `GatherMask` 已读死）。
⇒ 只剩「**不需要这个计数**」一条路：

**(b) 取消它的语义论证（可行、且只改一处）：**
L1535 的 `GatherMask` 把 `selt`（`ix` 的压实）落进 UB，`nh` 只用于决定「压实结果有几个有效元素」。
若不压实、**直接走掩码字**，则「个数」这个东西根本不出现：
```
对 w = 0 .. al/64-1 且 pos < end:
    word = mkw.GetValue(w)
    while (word && pos < end):
        b = ctz(word)                       // v653-bitscan 的 RadiusF2Ctz（L1460-1481 同族，5 级二分无循环）
        poolc.SetValue(pos++, nbase + w*64 + b)
        word &= word - 1
```
* 语义不变：`CompareScalar` 掩码 **LSB-first 已由 `v653-bitscan` 判题证实**（`AGENTS.md §0.7 第 4 条`），
  逐位扫出的 `li` 升序 == `GatherMask` 压出的 `li` 升序 ⇒ 池内容逐元素相同；
* `end = kk - cntA[qq]`（L1549）仍是硬上界 ⇒ first-K 与扫描序契约都不动；
* `hfastRun` 支的 `RadiusBandHit` 复核（L1559-1563）逐字保留，只是 `li` 来源换掉；
* 每命中仍 1 次 `poolc.SetValue`（这部分**不省**，见 §0.4(d) 的 v838 教训）。

**净删**：1 × `GatherMask`(2048 lane) + 1 × `V_S` 短停（每（查询,块））；计数词 `selv4[]`、`SetFlag/WaitFlag` 对可删。
**净增**：掩码字 `GetValue`（15.5 cycle/字，`AGENTS.md §0.7 第 5 条`）——按 c7 密度与 `end ≤ kk` 估计
每（查询,块）≤8 字（命中率 10–20 % ⇒ 填满 kk 只需扫 ~200–350 个位）⇒ ≈124 cycle，与删掉的量同量级。
⇒ **它是「换」，不是「删」；这正是 `v653-bitscan` 在 ms 三格「全在噪声内（−0.6 / −0.4 / +0.7 %）」的原因。**

**(c) L2886-2889 的 `sv0/sv1`、L1612 的 `rsv`：已经是弃读，不是杠杆（0 → 0）。**

**(d) L1627-1628 的段级 `V_S`：已经与查询数无关，是「每段一次」的下限，没有可摊的。」

**(e) 逐命中 `poolc.SetValue`（L1565）：不是 V→S，且删不掉**——
它要跨块累积池，再在段末压实成行（L1600-1626）。这条正是 `AGENTS.md §0.7 (d)` 的 `v838` 陷阱
（跨行重排 `(i, id)` 对要付逐命中向量化取出的 6 条 op），**不许碰**。

---

## 3. Q3 —— `VEC_QB = 16` 在哪、干什么、为什么没生效

* **定义**：L447 `constexpr int64_t VEC_QB  = 16;                // 一批查询（共享一次解交错 + 一次跨流水排空）`
* **用途**：只在**兜底臂** `RadiusVecGateScan`（fp32，L451-…）与 `RadiusVecGateScanHalf`（fp16）里当批步长：
  L487 `for (int64_t bq = qs0; bq < qs1; bq += VEC_QB)`、L488 `const int64_t nq = ((qs1 - bq) < VEC_QB) ? (qs1 - bq) : VEC_QB;`、
  L467/L476 `oGG = VEC_QB * VEC_GSL * 4`（16 条查询 × 256 gate 槽的 `gg` 命中池）；
  fp16 侧 L604/L614/L625-629 同构。
* **它确实是「把 16 条查询铺进向量宽度」的现成钩子**（每查询独占 `VEC_GSL=256` 个 gate 槽，
  一次 `Gather` 解交错、一次跨流水排空服务 16 条查询）——**但它不生效**，因为它是**最后一道兜底**：
  L3516-3518 / L3525-3527 —— 只有 `RadiusTile4Scan` 与 `RadiusGridScan` **都返回 false** 才轮到它。
  c1/c8 在 L3496 就被 `RadiusSmallDirect` 接走；c7/c2 在 L3516/L3525 被 `RadiusGridScan` 接走。
  ⇒ **四格一次都没进过 `VEC_QB` 臂**（与 `AGENTS.md §0.4` 的「现行进臂路由」自洽）。

---

## 4. Q4 —— `RadiusGridScan` 的三层循环头；查询维是否已向量化

```
L1400:  for (int64_t qoff = 0; qoff < nq; qoff += qchunk) {          // ① 查询分段（qchunk ≤ min(2048/kk, 32)）
L1401:      const int64_t cnq    = ((nq - qoff) < qchunk) ? (nq - qoff) : qchunk;
L1404:      const int64_t cnslot = cnq * kk;            // <= 2048（门 3）
L1434:      for (int64_t nbase = 0; nbase < n && remain > 0; nbase += NB) {   // ② 点块（NB=2048，c6 档 512）
L1490:          for (int64_t q = 0; q < cnq; ) {                           // ③ 查询内层（按批取 na 条）
L1495:              while (q < cnq && na < tbMax) { if (cntA[q] < (int32_t)kk) { … ++na; } ++q; }
L1523:              RadiusChainBatch<float>(d2b, ttb, c0, c1, ny0, ny1, na, al, mcnt, a.r2, mk4);  // mcnt = na*al
```
* `QM = GRID_QMAX = 512`（L727 定义、L825 `const int64_t QM = GRID_QMAX;`）**不是**这里的循环步长 ——
  外层实际步长是 `qchunk`（UB 容量派生，`≤ min(2048/kk, 32)`）。`QM` 在 `RadiusGridScan` 里只剩容量/门用途。
* **查询维已经向量化了一半**：`RadiusChainBatch` 一次跑 `na` 条查询（`mcnt = na*al` lane），
  但 `tbMax = min(4096/al, 2)`（L1488-1489）**硬顶 2** ⇒ `al=2048` 时 `tbc=2`，就是 2 条/批。
* ⇒ **`VEC_QB` 不在 `RadiusGridScan` 里**；`RadiusGridScan` 的「查询铺宽」是 `tbMax`（=2），`VEC_QB`（=16）只属于兜底臂。
  **把 `tbMax` 从 2 抬到 4/8/16 就是「把查询铺进向量宽度」的现成旋钮**（UB 预算：`oD2B/oTTB` 各 2×NB float = 16 KB，
  抬到 4 需 32 KB —— 受 `tailCap`（L1330）约束，`al=2048` 时**放不下**；这就是它顶在 2 的物理原因）。

---

## 5. 预算算术：为什么预登记判据「c1 ≤ −5 %」不可满足（卡点在这几行）

| 格 | 实测（v2335） | 地板 `t0(20)+prep` | 机身 | −5 % 需删 | 机身全删也只有 |
|---|---|---|---|---|---|
| c1 | 7.170 µs | 6.471 | **0.699** | 0.359 µs = **机身的 51 %** | −9.7 % |
| c2 | 6.683 | 6.471 | **0.212** | 0.334 µs = **机身的 158 %（不可能）** | −3.2 % |
| c7 | 7.177 | 6.471 | **0.706** | 0.359 µs = **机身的 51 %** | −9.8 % |
| c8 | 6.917 | 6.471 | **0.446** | 0.346 µs = **机身的 78 %** | −6.4 % |

* c1 / c2 的机身**根本装不下 0.35 µs** ⇒ 判据在 c1（0 V→S）与 c2（机身 0.212 µs）上**数学上无解**；
* c7 要删机身 51 %，而本方向唯一的对象 L1543 是「1 条 2048-lane `GatherMask` + 1 次 `V_S`」，
  且换成掩码走位后**还要加回 15.5 cycle/字的标量读** ⇒ 净收益 ≪ 0.35 µs `[UNVERIFIED]`；
* 机身其余部分是**点集 DMA 与写回 DMA**：c1 fp32 `x` = 2048×3×4 = **24.6 KB/核**（L2447 `DataCopy(raw, gx, nf8)`），
  按 50 GB/s 量级单核 ⇒ ≈0.49 µs `[UNVERIFIED]`，已占机身 0.70 的 70 %。
  ⇒ **c1 的机身是 DMA 价，不是 V→S 价**；这也解释了为什么「v637 判算术 ≈0」而机身仍有 0.7。
* 另注：`t0(20)=5.090` 本身 > c2/c8 的 `tbest`（4.527/4.660）⇒ **本机身下这两格到不了 1.00×**，
  与 `AGENTS.md §0.1 第 3 条`一致；要靠 V→S 追 0.35 µs 更无从谈起。

**卡点行号（逐条）**
1. **c1 无对象**：`radius.cpp:2691`（`selv` 弃读）、`radius.cpp:2901`（`kk&7==0` 时尾段不进）⇒ V→S = 0。
2. **c2 预算不够**：机身 0.212 µs < 判据 0.334 µs（`radius.cpp:1543` 是它唯一的 V→S，且已按 `na=2` 摊）。
3. **c7 要求删半个机身**，而唯一对象在 `radius.cpp:1543`；`GatherMask` 本身不能删（是压实本体），
   换成掩码走位是**等价替换**（v653 在 ms 三格已判「不是成本项」）。
4. **抬 `tbMax`（真·把查询铺宽）放不下**：`radius.cpp:1488-1489` + UB `tailCap` `radius.cpp:1330`。

---

## 6. 如果仍要花一发（建议，不是本次动作）

若 lead 决定继续投一炮，**必须先把判据改成单格可测的形态**，否则按现判据必然「非中」：
* 候选：`tbMax = min(4096/al, 2)` → 按 `tailCap` 动态算（`radius.cpp:1488-1489` + `1330`），
  只在 `cnq ≥ 4` 且 `al ≤ 1024` 时抬到 4。命中格只有 **c3/c4/c5**（ms，40 核）+ c6 真的 `NB=512` 档 ⇒ **µs 四格整体不动**。
* 或：掩码走位（§2(b)），**判据应写成「c7 ≤ −2 % 或 c7 无变化即判死」**——因为它是等价替换、量级在 ±2 % 内 `[UNVERIFIED]`。
* **两者都不满足现判据的 −5 %**，建议先裁决判据，再花额度。

---

## 7. `[UNVERIFIED]` 清单（本机无 NPU）

1. c1 机身 0.70 µs 内「DMA vs 向量 op」的占比 —— 只有 `x` 的字节数（24.6 KB）与 50 GB/s 量级估算，**未实测**。
2. L1543 那 1 次 `V→S` 的短停价（判题机上「一次 V→S ≈ 多少 cycle」全仓没有干净读数；
   `AGENTS.md §0.5 第 3 条`只给了**屏障** 1.04 cycle，依赖链 op 价 177–228 cycle 是把两道混算的旧账）。
3. 掩码走位后的净收益（删 `GatherMask`(2048) vs 加 ≤8 次 15.5 cycle 读）—— 与 v653 的 ms 结论一致方向，但 µs 格未测。
4. c8 的 `k` 值（决定 `kk&7`，即 L2901 尾段跑不跑）—— §0.3 只说 `K≥64=0`。
5. c2/c8 的 `m`（`AGENTS.md §0.3 ④` 明写「全仓唯一没测出来的形状参数」）⇒ 「每核几条查询」是估计。

---

## 8. 边界自检

本次只新增本文件（`handoff/gpt/**` = 自由写区），**未改任何冻结文件、未建 `ops/` 包、未 git、未发炮**。
`check_scope.py --check` 结果见交付正文。
