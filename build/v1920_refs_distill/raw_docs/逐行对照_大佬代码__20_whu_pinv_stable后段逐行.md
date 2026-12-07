# 20 · whu `pinv_stable.h` 后段逐行（206–2034）：主迭代引擎——四级精度门 + prepared 二档状态机 + 面板消元 + UB 再预算

> 本轮**逐行**读完 206–2034（共 1829 行），前段（6–206）见 `19_whu_pinv_stable前段逐行.md`。
> 诚实声明：**本段代码注释里没有任何 µs/% 实测数字**（前段也没有）。仅有的两段长注释是
> 谱隙证明（:643-644）和 zeroLow 优化论证（:685-688），已全文抄录。以下"好在哪里"的
> 量化依据均为代码结构证据（操作次数、屏障数、门限常量名），无实测数据处不编造。

---

## 一、实现方式（结构图 + 关键代码摘录）

```
StablePinv 主引擎（206-2034）
 ├─ RefineBroadcastEliminate{General/Fixed} :231-315   精化期广播消元（双 float），路由 :311
 ├─ #include "pinv_refinement.h" :316                  精化实现在外部文件
 ├─ QuickResidentSquare :317-448                       单精度驻留方阵求逆（快路径）
 ├─ ResidentSquare :449-537                            双 float 驻留方阵求逆（快路径失败兜底）
 ├─ AccurateSquare :538-654                            GM 行存储双 float 方阵求逆（最稳档）
 ├─ RestoreJacobi :655-665                             方阵失败后恢复原矩阵给 Jacobi
 ├─ BatchEliminate :666-699                            ★核心：双 float 批量消元（zeroLow 分支 :685-693）
 ├─ LocalInverseBody / QuickLocalInverse{Legacy,LogicalGeometry} :700-925
 │    └─ PAD 模板分档 40/48/56/64 :908-914
 ├─ PrepareGroupedCandidate<PACKETS> :926-939          候选主元行打包（8 字节包头）
 ├─ GroupedResidentPath<PACKETS> :940-1063             分组驻留（逐列）
 ├─ GroupedResidentPanels<PANEL> :1064-1253            8 列面板 + 两级归约选主元
 ├─ GroupedResidentPartialPanels<PANEL,LOGICAL> :1254-1538  16 列宽面板 + 活列裁剪 + pivotReciprocals
 ├─ GroupedResident :1539-1563                         三档路由（宽面板/窄面板/逐列）
 ├─ RebudgetWaveScratch :1564-1612                     ★失败路径 UB 槽位重切分
 ├─ WaveGroupedResident :1613-1741                     波前轮转版（batch/groups 轮）
 ├─ Parallel<READY> :1742-1890                         主入口：prepared 快路径 + Jacobi 特征分解
 ├─ ProcessPrepared/Init/Process :1892-2033            缓冲布局 + 单核串行版
 └─ 精度门四级：kDirectGateSquared → kDirectConditionLimit → kRefineConditionLimit → AccurateFull
```

关键摘录（每条行号已 grep 核对）：

- **两级归约选主元**（`GroupedResidentPanels :1130-1137`）：
  ```cpp
  WholeReduceMax(red, prod, uint64_t(64), static_cast<uint8_t>(chunks), 1, 1, 8);
  if (tail) WholeReduceMax(red[chunks*2], prod[chunks*64], static_cast<uint64_t>(tail), 1, 1, 1, 8);
  WholeReduceMax(prod, red, summaryMask, 1, 1, 1, 8); VS();
  best = prod.GetValue(0);
  uint32_t chunk = prod.ReinterpretCast<uint32_t>().GetValue(1) / 2;
  selected = chunk*64 + red.ReinterpretCast<uint32_t>().GetValue(chunk*2+1);
  ```
  `summaryMask[2] = {0x5555 & ((1<<(2*summaries))-1), 0}`（:1100）——每 64 元素归约出 (max,idx) 对，
  再用字节对掩码对"对"做第二次归约，**两次指令代替 O(chunks) 标量循环**。
- **PAD_MAX 负号吸收**（`PartialPanels :1364-1405`）：
  ```cpp
  Muls(v, columns[column*k8], -1.0f, k8);      // :1364  取负并入乘法
  Mul(x, norms, x, t.cols);                     // :1367  不再乘负
  if constexpr (PAD_MAX) divisor = -divisor;    // :1398
  v.SetValue(selected, PAD_MAX ? -0.0f : 0.0f); // :1405  置零也要保号
  ```
- **pivotReciprocals 跨阶段复用**（:1402-1403 写入，:1439-1440 读出）：
  ```cpp
  float reciprocal = 1.0f/divisor; pivotReciprocals.SetValue(column, reciprocal);
  Muls(u, u, reciprocal, PANEL);
  // 面板内消元阶段直接取回，避免第二次除法/开方
  float reciprocal = pivotReciprocals.GetValue(column);
  ```
- **prepared 二档状态机**（:1217-1221 判定、:1237-1239 落盘、:1246-1247 位图回收）：
  ```cpp
  bool prepared = sound && total*inverseTotal >= kDirectConditionLimit
              && total*inverseTotal < kRefineConditionLimit && ...;
  valid = sound && total*inverseTotal < kDirectConditionLimit;
  red.SetValue(0, valid?1.0f:(prepared?2.0f:0.0f)); Store(meta[kGroupFlags], red, 1); // :1239
  // 下一个 kernel：state>1.5 → bit(peer+4)（prepared），>0.5 → bit(peer)（valid） :1246-1247
  ```
- **消元只更新活列**（逐列版 `:1028`，面板版 `:1464-1465`）：
  ```cpp
  for (uint32_t col = (p+1)/64*64; col < s; col += 64) { ... MulAddDst ... }   // :1028
  bool consumed = (pivotColumn & 7)==7 || pivotColumn+1==t.cols;               // :1463
  uint32_t liveBegin = LOGICAL ? (pivotColumn/8*8 + (consumed?8:0)) : (pivotColumn+1)/8*8;
  uint32_t liveLimit = LOGICAL ? liveBegin + r8 + (consumed?0:8) : s;          // :1465
  ```
- **BatchEliminate zeroLow 注释（全文抄录，:685-688）**：
  > When both low parts are zero the product and its residual already satisfy
  > |residual| <= half an interval of the product, so the pair is normalised by
  > construction and renormalising it would be three operations for no accuracy.
  > The split operands are dead by this point and serve as the running error.
- **谱隙证明注释（全文抄录，:643-644）**：
  > The promised spectral gap bounds a discarded nonzero value by 0.1 times the threshold.
  > Such a value forces the inverse norm times this upper threshold to be at least ten.
- **RebudgetWaveScratch 槽位重切**（:1573-1575）：
  ```cpp
  uint32_t candidate = (12*initial + unused)/12;
  candidate = candidate < active ? candidate : active;
  while (candidate > initial && 12*initial/candidate + unused/candidate < 12) --candidate;
  ```
- **PACKETS 8 字节包头**（:936-937）：
  ```cpp
  u.SetValue(0,best); u.SetValue(1,static_cast<float>(static_cast<int32_t>(row)));
  Store(work[((column&1)*cores+core)*(rowLength+8)], u, rowLength+8);
  ```
- **kPrepared 三标量缓存**（:1237 与 :1760-1761）：
  ```cpp
  red.SetValue(0,total); red.SetValue(1,inverseTotal); red.SetValue(2,power); Store(meta[kPrepared],red,3);
  // Parallel 里直接读回：
  Load(gather, meta[pinv::kPrepared], 3);
  float cachedTotal=..., cachedInverse=..., power=...;   // :1761
  ```

---

## 二、好在哪里

1. **两级 WholeReduceMax 找全局主元**（:1130-1137、:1373-1383）：先 64 元素一组归约出
   (max,idx) 对，再用 `summaryMask=0x5555`（:1100/:1338）对归约结果做第二次归约。
   **索引解码只做两次 GetValue**（:1136-1137）。相比逐 chunk 标量比较（else 分支 :1144-1148
   被保留为 GROUP=false 兜底），GROUP=true 分支把标量循环变成了纯硬件归约。
2. **四级精度门把矩阵路由到 4 档算法**（:434-438、:1049、:1217-1221、:752、:1872、:1873）：
   - `inverseTotal*cutoff² < kGapGateSquared` → 谱隙证明通过，接受；
   - `total*inverseTotal < kDirectConditionLimit` → 直接接受；
   - `< kRefineConditionLimit` 且资源够 → 转入 RefineResident 精化；
   - 方阵大且病态（`smallest < maxNorm*1e-4`，:1872）→ AccurateSquare 双 float 兜底；
   - `rows≤32 && scale<0.001`（:1873）→ AccurateFull 全双精度兜底。
   **每个门都有明确数学含义，不是拍脑袋的 epsilon。**
3. **prepared 二档状态机（本轮最大亮点）**：病态矩阵不丢弃，而是把
   `(total, inverseTotal, power)` 三个标量存进 GM 元数据（:1237/:1522/:1727），
   置位 `kGroupFlags=2`（:1239），**下一个 kernel 用 TILING_KEY_VAR 编译期门**（:1764-1778）
   直接 `RefineResident(...,true,cutoff,true)`（:1766）从已写好的 result 上精化——
   **跨 kernel 的两阶段求逆**，把"补偿更新"的代价摊到了独立 kernel。
4. **PACKETS 候选行包头**（:936-937）：把 (best, row) 写进候选行前 8 个 float 一起 Store，
   下游 `Copy(gather, tileLow, 8, cores, {1,1,1,(rowLength+8)/8})`（:993-994）一次搬出
   全部核的包头——**省掉一次 meta 区往返 + 一次同步**。
5. **消元列起点裁剪**（:1028、:1464-1465）：主元列之前的列已消元，不再更新；
   `consumed`（:1463）进一步把 8 对齐边界外不用的列也裁掉。下三角工作量减半以上。
6. **zeroLow 分支复用死变量**（:685-693）：`ql`/`qh` 分裂完就死了，直接拿 `qh` 当误差寄存器，
   `ph=product, pl=e` 免一次归一化三操作——注释把数学论证写全（见上节抄录）。
7. **RebudgetWaveScratch UB 再预算**（:1564-1612）：分组失败时 `t.resident` 缩回 `active`，
   释放的 `freedRows` 连同 `batchPrecision` 区重新切成 12 个 slot（:1580-1585/:1603-1608），
   **`t.inverseTile` 反而可能变大**（candidate 公式 :1573）——失败不是白失败，内存回收再利用。
8. **下一主元预取**（:417-423、:1033-1037）：消元期间用 Gather+WholeReduceMax 预扫描
   `p+1` 列的 max，消元结束直接存 meta（:424/:1039-1042）——**主元选择延迟被消元吸收，
   每列少一次全核同步**。
9. **PAD_MAX 负号吸收**（:1364/:1367/:1398/:1405）：把 `Muls(v,-1)` 合并进数值通路，
   置零用 `-0.0f` 保号，省一趟全量取负。
10. **pivotReciprocals 复用**（:1402-1403→:1439-1440）：主元倒数在选主元阶段算一次，
    面板内消元阶段直接读回，省掉重复除法（面板 16 行 × 每 kernel 多列）。
11. **WAVE 版单缓冲**（:1928-1931）：`singleResident` 时 `residentBuffers=1`，
    `tileLow` 复用 `tileHigh[lowOffset]`（Rebudget :1567）——**双 float 的 low 半区不用另开缓冲**。
12. **转置装载一步到位**（:1784-1786、:1955-1957）：`t.m>=t.n` 时列向量按步长
    `(t.n-1)*4` 的 DataCopyPad 直接入 UB，再标量摊平 `x.SetValue(j, gather.GetValue(j*8))`。

---

## 三、不容易想到的

1. **prepared 用浮点数编码状态**（:1239 `valid?1.0f:(prepared?2.0f:0.0f)`）：状态机三态
   存一个 float，下游用 `>1.5 / >0.5` 两次比较解码（:1246-1247）——省一次 int 解释。
2. **norms 的双语义**：正数 `p+1` = 行 p 被换到位置 norms 行（:365/:999），负数
   `-(first+column+1)` = 面板列的置换记录（:1152），输出时 `-norms.GetValue(...)-1`
   还原目标行（:1229/:1514）——**一个数组同时当置换表和"已用"标记**。
3. **TILING_KEY_VAR 编译期裁剪**（:1764-1778）：`#if defined(TILING_KEY_VAR) &&
   (TILING_KEY_VAR & PINV_KEY_CUBE) && (TILING_KEY_VAR & PINV_KEY_WINDOW)` 下 READY=true
   时跳过 `result→tileHigh` 装载直接精化——**用编译期 tiling key 消除运行期分支**。
4. **Round-robin Jacobi 配对**（:1822-1825）：`roundCols` 先偶数化（:1752），
   `p = slot==0 ? roundCols-1 : (round+slot)%(roundCols-1)`——循环赛调度，
   每轮所有列对恰好覆盖一次，且天然多核并行（slot 按 core 分）。
5. **Jacobi 范数缓存自适应开启**（:1850/:2006）：`changed < kJacobiNormCacheRatio * cols*(cols-1)`
   才 `CacheNorms()`——**旋转少时缓存不值得，旋转多时才切 cached 模式**（cached 模式
   `a=x.GetValue(s)` 增量更新，:1829/:1837-1841）。
6. **Jacobi 后范数经 GM 转发**（:1852-1856）：各核把自己的列范数写 `meta[512+i*8]`，
   再用步长 28（=32-4）的 DataCopyPad 一次摊平进 UB——多核各写各的槽位，
   无需 reduce，一次搬运收齐。
7. **LogicalGeometry 的编译期 stride 遮蔽**（:833 `constexpr uint32_t stride = 2*PAD+8`）：
   模板版本里成员 `stride` 被局部常量遮蔽，`PAD=40/48/56/64` 对应 stride=88/104/120/136，
   **UB 布局按编译期值收紧，运行期 t.cols 只决定 n**（:834 `ALIGNED ? PAD : t.cols`）。
8. **max 归约的三档降级**（:1286-1304）：`maxChunks≤255 && ≤8*t.rows && scratch 够`
   → 两级归约；否则逐行 ReduceMax——**同一语义三个实现按资源路由**，与 :1111-1115
   的常量门是配套的"资源适配器"模式。
9. **QuickLocalInverseLogical 的 pivotOrder 逆置换输出**（:867 写、:891-894 读）：
   消元时物理行不移动（只标记 available），最后 `DataCopy(lowMatrix[target*stride],
   matrix[row*stride])` 一次逆置换回逻辑顺序——**消元期零搬运，输出期一次归位**。
10. **GroupedResident 三档路由的资源不等式**（:1540-1562）：宽面板 16 需要
    `t.cols*16 + 16*stride ≤ t.cols*stride`（:1545），8 面板需要 `t.cols*8+8*stride ≤ t.cols*stride`
    （:1554），逐列 PACKETS 需要 `2*cores*(rowLength+8) ≤ t.cols*stride`（:1559）——
    **面板宽度由"面板暂存区必须塞进工作区"的不等式决定**，不是拍出来的 8/16。

---

## 四、容易想错的

| 陷阱 | 正解（行号） |
|---|---|
| summaryMask 掩码想扩到任意 chunks | `0x5555` 只有 8 个字节对（:1100/:1338），`summaries>8`（t.cols>512）掩码静默截断，归约结果错——靠 tiling 保证 |
| 主元核也发 MTE2_V 屏障 | :1027 只对 `core != pivot%cores` 发——主元核 :1006 的 DataCopy 后无屏障，依赖 :1024 的 `PipeBarrier` 和后续时序，**这个不对称是潜在竞态**（见五-反面2） |
| prepared 输出要除 power | 不除：:1224/:1508 `valid ? 1.0f/power : 1.0f`——prepared 时 result 里存的是缩放域值，精化在缩放域做完一起还原 |
| norms 是无符号置换 | 有符号双语义：正=置换+1（:999），负=面板置换（:1152），读时统一 `-norms-1`（:1229/:1514） |
| Brcb 布局参数照抄 | 三种布局并存：`{1,8}`（:1015）、`{2,16}` PACKED 紧凑（:872）、`{stride/8, stride}` 稀疏（:873）——PACKED 时 MulAddDst 的 dstStride 是 2 不是 stride/8（:877） |
| LogicalGeometry 的 stride 是 t.stride | 是 `2*PAD+8` 编译期值（:833），遮蔽成员；PAD 档位错一档 UB 就越界 |
| 两级归约直接对 prod 归约 | 第二级是对**归约结果的 (max,idx) 对**归约，掩码是字节对 0x5555；idx 解码要 `/2`（:1136） |
| PAD_MAX 模式下 v 置零用 0.0f | 必须 `-0.0f`（:1405）：因为数值已整体取负，+0 会在后续乘法里引入符号翻转 |
| Rebudget 的 candidate 直接取 (12*initial+unused)/12 | 还要 while 校验整除约束 `12*initial/candidate + unused/candidate >= 12`（:1575/:1598），否则 12 个 slot 切不满 |
| Round-robin 配对直接 p=round, q=slot | 要 `roundCols` 偶数化（:1752）+ `(round+slot)%(roundCols-1)` 循环赛公式（:1824-1825），漏掉会漏对/重对 |

---

## 五、与我方对照（含反面）

### 他做得好的、我们该抄的

1. **prepared 二档状态机**（:1217-1239 + :1759-1779）：我们的 pinv v189 是"per-call 补偿更新"，
   他是"per-call 直接接受 + 跨 kernel 精化"。**两个 kernel 用 GM 元数据握手**，
   TILING_KEY_VAR 保证只有 CUBE+WINDOW 组合才走快路径（:1764）。这比在单 kernel 里
   塞精化更干净：第一 kernel 求逆+落盘，第二 kernel 纯精化。
2. **两级归约选主元**：我们跨核找 max 还是"标量循环 + 一次 reduce"（前段 :146-158），
   他这里进一步做了**组内两级归约**（:1130-1137），连组内标量循环也消灭了。
   `summaryMask` 字节对掩码是通用套路，值得进 R5。
3. **消元列起点裁剪 + consumed 逻辑**（:1028/:1463-1465）：我们的批量消元历来全列更新，
   他的 `(p+1)/64*64` 和 `liveBegin/liveLimit` 是纯收益优化，零精度代价。
4. **失败路径 UB 再预算**（:1564-1612）：我们失败就 fallback，他是**失败后重切内存、
   inverseTile 还可能变大**。`12*initial+unused` 的整除校验循环（:1575）是防呆关键。
5. **四级精度门**（:434-438/:1049/:1217-1221/:1872-1876）：门与门之间是**数学证明**
   （谱隙注释 :643-644），不是经验 epsilon。我们的门大多是单阈值，值得学这套分层。

### 他自己也没做好的（反面）

1. **AccurateSquare 输出是逐元素标量循环**（:647-651）：
   ```cpp
   for (uint32_t j = 0; j < t.m; ++j)
       output.SetValue(j, (x.GetValue(r8+j)+y.GetValue(r8+j))/power);   // :649
   ```
   每行 t.m 次 SetValue+GetValue 标量往返；而 1228-1231 的 DataCopyPad 行输出就在隔壁文件段。
   这是兜底路径不优化，但兜底路径恰恰是病态矩阵——最慢的路径叠加最慢的输出。
2. **主元核的屏障不对称**（:1027）：`if constexpr (!PACKETS) if (core != pivot % cores)`
   才发 MTE2_V 屏障，但主元核在 :1006 刚做过 `DataCopy(tileHigh[...], u[...])`（MTE2→V），
   :1030 的 MulAddDst 读同一块 tileHigh。当前靠 :1024 `PipeBarrier` + :1033 Gather 的时序
   隐式兜住，**没有显式屏障，换编译器/换指令排布就可能踩**。
3. **summaryMask 的静默上限**（:1100/:1338）：`0x5555` 最多 8 个字节对，t.cols>512 时
   `(1<<(2*summaries))-1` 会把掩码截到 16 位之外——**没有 assert，没有降级路径**，
   只能靠上层 tiling 保证。对比他对 scratch 的资源检查（:1268/:1478-1479）细致得多，
   这里是个缺口。
4. **两条几乎重复的消元路径**（:375-386 标量因子版 vs :395-415 inverseTile 分块版；
   :1111-1149 与 :1363-1395 两组近乎相同的两级归约代码）：GROUP/PAD_MAX 两套
   `if constexpr` 复制粘贴，改一处容易漏另一处（:1387 的 else 分支里 `prod` 在
   PAD_MAX 下甚至不是最新值——它是被 :1368 的 `else` 才赋值的，GROUP&&!PAD_MAX 组合
   之外这条路实际不可达，属于死代码风险）。
5. **magic number 门**（:1872 `smallest < maxNorm*1.0e-4f || scale*Root(smallest) < 0.02f`）：
   相比 :434 起的有名字的常量（kGapGateSquared 等），这一行的 1e-4/0.02 没有常量名、
   没有注释依据——同一文件内命名规范不统一。
6. **Rebudget 的 O(candidate) 标量循环**（:1575/:1598）：candidate 最多几百，
   while 每次回退 1——小问题，但在全向量化的文件里是显眼的标量循环。

### 与我方代码的差距清单（可直接执行）

- 我们的主元交换后统一发 MTE2_V；他是分角色发（:1027）——**学他的"按需屏障"省同步，
  但要补主元核的显式屏障**（学一半，别学缺口）。
- 我们输出统一 DataCopyPad；确认没有 :649 式逐元素 SetValue 残留。
- 把"门限带数学注释"写进我们的常量定义（学 :643-644 的注释风格）。
