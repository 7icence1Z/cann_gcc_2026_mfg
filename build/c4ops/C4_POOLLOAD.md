# `152 cycle/点` 三问三答：**不是 GM 标量读，你的 146 假设被代码直接否掉**

> 一行判决：**c4 的池装载没有任何逐点成本** —— fp32 档是「每槽每面一次 `DataCopyPad`」，槽**已经把 3 个 x 相邻格并成一段**、
> 而"按格连续"的坐标副本是**我们自己**物化在 `out` 的 `o0` 字节里的（`workspace` 仍为 0）。
> ⇒ `152 = 20 500 / 135` 的**分母是错的**：池里没有"逐点"这个计费单元。你的封存判据挂在这个数上，**前提不成立**。

## ① `PoolLoadH` 到底怎么搬？——**不是逐点，名字最像的那个还是 fp16 专用**

**fp32（= c4 的档）**：`RadiusGlobalCSR` L5090–L5103

```cpp
5092  for (int32_t s = 0; s < nsl; ++s) {
5094      const int32_t cstart = u.cOff.GetValue((uint32_t)sCell[s]);          // 段首（GM 点号）
5095      DataCopyPad(u.ppx[wr], gSX[cstart], {1u, (uint32_t)(ccnt * 4), 0u,0u,0u}, padF);
5096      DataCopyPad(u.ppy[wr], gSY[cstart], {1u, (uint32_t)(ccnt * 4), 0u,0u,0u}, padF);
5097      if (DD == 3) { DataCopyPad(u.ppz[wr], gSZ[cstart], …); }
5100      DataCopyPad(u.ppj[wr], gSJ[cstart], {1u, (uint32_t)(ccnt * 4), 0u,0u,0u}, padF);
5101      wr += (ccnt + 7) & ~7;
```

- `nsl` **不是 9**：L4959–L4969 的内层把 **3 个 x 相邻格并成一槽**（`sCell[nsl] = cf0`、`sCnt[nsl] = rlen` 是三者之和）
  ⇒ 一个池 = **3 槽**（3×3 的三行）。
- ⇒ 每池 `3 槽 × 3 面（x, y, j）` = **9 次 `DataCopyPad`**；26 池/核 ⇒ **≈234 次 DMA/核**。
- **`RadiusCsrPoolLoadH`（L4157）是 fp16 专用**，而且它的主体是 **一次连续 `DataCopy`**（L4163），只有 `[bulk, cnt)` 的 **≤15 个 lane** 走 UB 标量读（L4167，注释 L4153 明写"UB 标量读 7.4 cycle/次，比逐点 GM 读省 ~10×"）。
- **逐点 `GetValue`** 在这条路径上只出现在 L5072–L5078，那是 **fp16 的 ≤7 点尾巴**（`bulk = ccnt & ~7`），且读的是 UB 里的 `p32`，不是 GM。

**⇒ 假设否掉：没有"每点 2 次 GM 标量读"。`73` 这个价在池装载里一次都没被用到。**

## ② "散还是连续"——这个问题不存在：**已经连续**

你担心的链条是「`SortPoolG` 后的点在原始 `x` 里不连续 ⇒ 一次性搬要 gather ⇒ GM 没有 gather」。
真实现状把这条链**整条绕过了**：`gSX/gSY/gSJ` **不是**原始 `x/y`，而是**我们自己物化的按格排序副本**
（`b0 + sxOff` / `b0 + sjOff`，L4362–L4365、L4398–L4401），`cOff` 是它的前缀和表（L5094 直接当段首用）。
⇒ 池的每一槽在 `gSX` 里就是**一段连续地址**，所以才能一次 `DataCopyPad` 搬 `ccnt × 4 B`。
**"一次性搬进 UB"不是替代方案，它就是现状的形态。** 你给的两个分支（散⇒不可削 / 可削）**都不适用**。

## ③ `workspace = 0` 禁掉的是什么？**不是 GM scratch**

- 你们一直在用的这条臂，**GM scratch 就在输出缓冲里**：`b0` 是 `o0` 区的基址，`sxOff/sjOff` 是它内部的布局偏移（L4362–L4365）；
  注释 L4396/L5022 逐字："`o0` 的布局 … `workspace` 逐字节未变"。
- ⇒ 红线禁的是 `GetWorkspaceSizes(1)[0] != 0`（`AGENTS §3` ②，罚 ≈1.1 ms），**不是**"不许有临时 GM"。
  本臂的按格副本（`n` 点 × (2 面 + j) ≈ 184 KB）恰好塞进 `out`（`m×k×2` int64 ≈ 3.9 MB）尚未写数的字节里。
- ⇒ **"按段连续"那半条退路根本没被禁** —— 它就是现在的做法，而且不花一个字节的 workspace。

## 判决

**「152 = GM 标量读」不成立；「不可削」这个结论也就不成立 —— 但反过来我也没有可削的设计。**

把 `20 500 cycle/池` 拆到我读得出来的每一项的**上界**（`675 k cycle/核` = 422.170 µs × 1.6 GHz，26 池/核）：

| 项 | 量 | 上界 |
|---|---|---|
| 9 次小 `DataCopyPad`/池 ⇒ 234/核（基址任意对齐、`blockCount=1`、≈60 B/次） | 234 | ~70 k（10 %）@300 cycle |
| `RadiusSortPoolG`（`al = 192` lane 整池排序 = 6×`Sort32` + `MrgSort`） | 26 次 | ~52 k（8 %） |
| 每查询 12 op × `al = 192`（`Adds`×2 + `Mul` + `Add` + `CompareScalar` + `Duplicate`×2 + `GatherMask` + `Cast`） | 190 查询 | ~80 k（12 %） |
| 4 × `Duplicate` 投毒（`al = 192`）/池 + `qcb/qif` DMA + `pCN[qi]` | 26 池 | ~10 k（1.5 %） |
| **可点名小计** | | **~31 %** |
| **不可归因（小 DMA 延迟串行化 / 屏障 stall / 体量税）** | | **~69 %** |

⇒ **c4 **不封存**（没有一条被证否的成分能解释它），但"读码归因"这条路**封存**：剩下 69 % 没有单项结构，
判题机无 `PRINTF`（`AGENTS §3` ⑤ 且禁用），`[SETL]/STAT` 只有本地 shim 而 shim 无排序/MTE 模型 —— **它只能靠受控 A/B 逐项删，一次最多值个位数 %**。

**顺带一条免费的死代码（不建包）**：L5002 `Duplicate(u.ppz, POISON, al)` 无条件执行，但 `ppz` 在 `DD == 2` 下只被 `if (DD == 3)` 的 DMA 用
⇒ c4 上 26 池 × 192 lane ≈ **1 k lane/核 ≈ 0.4 %**，低于噪声底，**不值得一发**。

## 台账
未建包、未发炮、未 git、`ops/` 一字未动。读码范围：L3917–3946、L4149–4200、L4955–5115、L5124–5245、L5244–5346 + `gSX/gXY/sxOff` 绑定点。
