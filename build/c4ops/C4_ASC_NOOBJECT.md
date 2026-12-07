# `v2478-c4asc` 前置读码：**本设计无对象**（停，不建包）

> **判决：c4 走的 `spOK` 分支（`op_kernel/radius.cpp` L5213–L5243）已经就是"`CompareScalar` → `GatherMask` 压实 → `nhv` 取计数 → `Cast` → 写"，
> 没有 32 槽 × `al` 的逐槽插入。⇒ 换无可换，`v2478-c4asc` 不建。**
> 顺带把"3 550 cycle/查询 = `3k·as` 96 条 op"这条归因**自己否掉**（它把 c3 的 96-lane 小排序和 `!spOK` 的标量插入，读成了 c4 的成本）。

## 1. 前置读码（父包 `v2335-us4-fma`，与 `v2469-nocsr` kernel 同 md5）

`RadiusGlobalCSR` 的批循环（`nb = min(qm−q, TbB, rowBo)`，L5136–5140）在 `CompareScalar`（L5213）之后**分两支**：

```cpp
5213  CompareScalar(u.msk, dB, a.r2, CMPMODE::LE, (uint32_t)w);
5215  Duplicate(u.row32, (int32_t)-1, (uint32_t)(nb * kk8));
5217  if (spOK) {
5221      Duplicate(u.dd, -1.0f, (uint32_t)w);            // 预填 -1 ⇒ 尾部天然 (-1,-1)
5225      for (tq < nb) GatherMask(ddI[tq*as], ppj, msk[(tq*as)/32], true, al, {1,1,0,0}, nhv[tq]);   // ← 压实
5231      PipeBarrier<PIPE_ALL>();                         // 整批**一次** V→S：nhv[] 可见
5232      for (tq < nb) {
5235          nhx = nhv[tq];  cnt = min(nhx, kk);  nc8 = (cnt+7)&~7;
5239          Cast(rw, u.dd[tq*as], CAST_NONE, nc8);       // ← 已是删掉插入后的形态
5241          pCN[qi] = (float)cnt;
5244  } else {
5259      GatherMask(u.hits, ppj, msk[...], true, al, {1,1,0,0}, nh);      // 单条查询压实
5266      if (qsArm && nhx<=96) { … 96-lane 小排序（Sort32 + MrgSort + Gather'off8'）… }   // ← c3 的腿
5321      else { for (t < nhx) { … 标量 shift-insert O(nhx·kk) … } }                     // ← c3 的 62 % 落这里
```

**⇒ `spOK` 臂里没有任何插入/排序**：`GatherMask` 的 `nhv[tq]` 就是 `rsvdCnt`（命中数），`Cast` 直接把压实的 `j` 写成 int32，
尾部 `[cnt, nc8)` 由 L5221 的 `-1` 预填天然覆盖。**这正是我提案要写的东西，父包已经写了。**

## 2. 我上一轮的归因错在哪

| 我引的"96 条 op" | 真身 |
|---|---|
| `3k·as` 逐槽插入 | **L5321–5345 的标量 shift-insert**，只在 `!spOK` 且 `!qsArm` 时执行 |
| 96-lane 小排序 | **L5299–L5309** `Sort32`+`MrgSort`+`Gather`，只在 `qsArm`（c3：`al64=576 ≥ 512 ∧ qn<8`）时执行 |

两者**都不是 c4 的路径**。`v2188` 那句"c3 实测 `qsArmOK=0` ⇒ 62 % 查询退回 `O(nhx*kk)` 标量插入排序"说的是 **c3**，
我把它平移到了 c4 —— 这是本次唯一的方法错误，且它自己带着反证：

**c4 一定在 `spOK` 臂**：设它走标量 shift-insert，`nhx ≈ 37`、`kk = 32`，每命中 ~16 次 `GetValue`+`SetValue`
（UB 标量访问 7.4 cycle，`AGENTS §0.7-5`）⇒ ~300 cycle/命中 ⇒ **≈11 000 cycle/查询** ⇒ `7 585 × 11 000 / 40 = 2.1 M cycle/核 ≈ 1 300 µs`，
是实测 422 µs 的 **3 倍**。⇒ **实测值本身就排除了标量插入臂。**

## 3. 那 3 550 cycle/查询 到底是什么（新账，未闭合）

按代码重排 c4（`spOK=1`）的每核预算 `675 k cycle`（= 422.170 µs × 1.6 GHz）：

| 项 | 每查询 op | 折算 |
|---|---|---|
| `Adds(tgt, src, −y, al)` × 2 维 + `Mul` + `Add`（`w = nb·as`） | ≈ 4 op × 192 lane | ~420 cycle |
| `CompareScalar(w)` + `Duplicate(dd, w)` + `Duplicate(row32, nb·kk8)` | 3 op | ~105 |
| `GatherMask(al)` + `Cast(nc8 ≤ 32)` | 2 op | ~70 |
| 标量：`qcb.GetValue` / `qif.GetValue` / `pCN[...]` 存 + 整批一次 V→S | ~4 标量 | ~30–300 |
| **小计（每查询）** | | **≈ 600–900 cycle** |
| **余下 `675 k − 190 × 750 ≈ 533 k` 分给 26 个池** | | **≈ 20 500 cycle/池** |

⇒ **c4 的成本在"每格流水"（26 池/核 × ~20 500 cycle），不在每查询的处理链。**
每池 = 载入（`RadiusCsrPoolLoadH`）/ 格号（`RadiusCsrCid*`）/ 40 行直方图 / `RadiusSortPoolG` 排 135 个键。
`20 500 / 135 点 = 152 cycle/点` —— 与"每点 6-op 地板 0.094"差三个数量级，这才是洞。

**⚠️ 这一项与"池数"旋钮的关系我上页已经算过、且现在更硬**：池的总点数触 = `池数 × 池长 = 9n`（3×3 重叠恒定）
⇒ 池数减半只改"几次流水"，不改"点触总数"；而固定项（直方图/排序的批处理腿）只占其中一部分 ⇒ 上页"−30 % 不可达"的结论**不变**。

## 4. 唯一能重开这条线的实验（需要能发炮的人）

**一个探针包**，在 `RadiusGlobalCSR` 的每格流水里插 6 个相位计数（`LoadH` / `Cid` / 直方图 / `SortPoolG` / 查询批 / 写回），
外加 `spOK` 逐格 0/1 计数与 `nhx` 直方图。**只有它能回答"20 500 cycle/池 花在哪"，我读码读不出来。**
本机做不了：shim 无排序模型（`AGENTS §7`），`spCal` 自检的结论在 shim 上没有意义。

## 5. 台账

- **未建包**（`v2478-c4asc` 不成立）、**未发炮**、**未 git**、`ops/` 与本包一字未动。
- 本页只读了三段：L5130–5245、L5244–5346、以及父包 md5 核对（与 `v2469-nocsr` 一致）。
- 预登记作废：`c4 ≤ 340 / ≤ 250 / ≥ 410` 三档**随本设计一同作废**，不要在台账里留作"未兑现"。
