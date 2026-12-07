# v2595-qtile7 · 第 1 步（结构图）+ 第 2 步（逐查询尾巴）—— 结论：**不成立**

基准包 = `ops/radius/v2571-yub`（`op_kernel/radius.cpp` 366 099 B，md5 `c362617b95b74b3378008a34332fb4f86`，6417 行，CRLF 0）。
本文件只写结构事实与实测计数，**没有改任何代码**（`ops/` 下未新建包，见 §5）。

---

## 1. c4 真正走的代码：`RadiusGlobalCSR`（L4376 起），格循环体 L5120–L5700

c4 = D=2 / k=64 / h=37 / fp32 / `blockDim=40` / `!seg` ⇒ 40 核全进 CSR 臂，`spOK = true`（`spok=poolg=1047`）。

| 行 | 代码 | 维度 |
|---|---|---|
| L5158 | `const int32_t al64 = (used + 63) & ~63;` | c4 平均池 245.3 ⇒ **al64 = 256** |
| L5186 | `const uint32_t al = (uint32_t)al64;` | al = 256 |
| L5314 | `qm = (qn - qp) < qblk ? (qn - qp) : qblk` | `qblk=128` ⇒ **qm = qn**（本格全部查询） |
| L5402–5404 | `as = (al > 0u) ? al : 256`（fp32 分支） | **as = al = 256** |
| L5406–5408 | `TbB = pcap/as = 4096/256 = 16` | — |
| L5409–5410 | `rowBo = (pcap/2)/kk8 = 2048/64 = 32` | — |
| **L5414** | `while (q < qm)` | 批循环 |
| **L5415–5418** | `nb = min(qm-q, TbB=16, rowBo=32)` | ⇒ **nb = qm = qn** |
| **L5425** | `const int32_t w = nb * as;` | w = nb·256 |
| **L5426** | `for (d = 0; d < DD; ++d)` | **维循环** |
| L5427 | `src = (d==0) ? u.ppx : u.ppy` | 点平面（整格共享） |
| L5428 | `tgt = (d==0) ? dB(u.dd) : tB(u.tmp)` | 距离/中间平面 |
| **L5429–5432** | `for (ts = 0; ts < nb; ++ts) { y = u.qcb.GetValue(d*qblk+q+ts); Adds(tgt[ts*as], src, -y, al); }` | **唯一的逐查询向量 op：nb 次 × al lane** |
| L5433 / L5435 | `PipeBarrier<PIPE_V>()` | — |
| L5434 | `Mul(tgt, tgt, tgt, w)` | **已整格（w lane）** |
| L5436 | `if (d) Add(dB, dB, tB, w)` | **已整格（w lane）** |
| L5438–5489 | `ignSame` 标量罚链（`a.ignSame` 时；**0 条向量 op**） | — |
| **L5491** | `CompareScalar(u.msk, dB, a.r2, LE, w)` | **已整格（1 次/批；cmp=1064 ✓）** |
| L5493 | `Duplicate(u.row32, -1, nb*kk8)` | 1 次/批 |
| L5499 | `Duplicate(u.dd, -1.0f, w)` | 1 次/批 |
| **L5503–5508** | `for tq: GatherMask(ddI[tq*as], ppj, msk[tq*as/32], true, al, nhv[tq])` | 逐查询（gmsk=7585 ✓） |
| **L5509** | `PipeBarrier<PIPE_ALL>()` | **整批一次 V→S（非逐查询）** |
| **L5510–5521** | `for tq: Cast(rw[tq*kk8], u.dd[tq*as], nc8); pCN[qi] = cnt` | 逐查询 |

### 1.1 三个平面的下标（c4 实际值：as=al=256，kk8=64，w=nb·256）

令批内一维车道号 `L = ts*as + j`（`ts ∈ [0,nb)`、`j ∈ [0,al)`、`L ∈ [0,w)`）：

- `dist` 平面 = `u.dd`（偏移 `oDD`）：`dB[L] = Σ_d (P_d[j] − Y_d[ts])²`，第 `ts` 行占 `[ts*as, ts*as+al)`，`[ts*as+al, (ts+1)*as)` 是上一格的陈旧值（`as == al` 时为空）。
- `term` 平面 = `u.tmp`（偏移 `oTM`）：`tB[L] = (P_{d}[j] − Y_{d}[ts])²`（当前维，d=0 的 `Mul` 结果在 d=1 被覆盖前已并入 `dB`）。
- `mask` 平面 = `u.msk`（偏移 `oMK`，512 B = 4096 bit，**bit L ↔ 车道 L**，LSB-first）：bit `L` = `dB[L] <= r2`；第 `ts` 行取字 `u.msk[ts*as/32]`。
- `hits` 平面 = **复用 `u.dd`**：`u.dd[tq*as + i] = ppj[j_i]`（`j_i` = 第 `ts=tq` 行掩码的第 i 个置位），`i < al ≤ w`。
- 输出行：`u.row32[tq*kk8 + i] = (int32_t)u.dd[tq*as + i]`，`i < nc8`；计数走标量 `pCN[qi] = (float)cnt`。

### 1.2 把两个维度压成一维后**应该**出现的下标公式

`L = ts*as + j` ⇒ 反解出两条（这是本炮唯一要引入的公式）：

```
y 侧车道  = L / as      （即 L div as）→ 取 Y_d[ts]，一维像 = Gather(yrep, u.qcb, idxB, 4*(d*qblk+q), w)
点侧车道  = L % as      （即 L mod as）→ 取 P_d[j] ，一维像 = Gather(prep, P_d,  idxA, 0,              w)
距离      = dB[L] = P_d[L % as] − Y_d[L / as]     ⇒ Sub(dB, prep, yrep, w)
```

`idxA[L] = 4*(L % as)`、`idxB[L] = 4*(L / as)`（`Gather` 的索引是**字节**偏移）。这两张表是 (L5429–5432) 压成一条 `Sub` 的全部代价来源 —— 见 §3。

---

## 2. 第 2 步：压平之后还留不留「逐查询尾巴」？

**留，但它不是新引入的，也不是 `v1730` 那种尾巴。**

- L5503–5508 的逐查询 `GatherMask`、L5510–5521 的逐查询 `Cast` 与标量 `pCN[qi]`，**在父包里就已经是逐查询的**，而且被题面契约钉死：每条查询有自己的命中集、自己的 first-K、自己的输出行。这一段的 **V→S 已经是整批一次**（L5509 单道 `PIPE_ALL`，v2091 QBT），不是逐查询一次。
- `v1730` 判负的原因是**跨格**32 条查询塞进 2048 lane ⇒ 每条查询要 gather 自己那份**点表**（点表不同）。本炮合并的是**同格**查询，点表逐字节相同 ⇒ 点侧只需广播、不需 gather。两者结构不同。
- ⇒ 结论：**压平不会新增逐查询回读；但代价是「能压的只剩 L5429–5432」。** 格内其余全部已经是一趟一格（`Mul`/`Add`/`CompareScalar`/`Duplicate`/单道 `PIPE_ALL`）。

---

## 3. 实测计数：可合并份额只有 11.0 %

命令（只读父包，不改任何东西）：`python -X utf8 -B build\c4sel_count.py v2571-yub`
fixture：`c4-n24025-m7585-k64-f32`，PASS，`csrok=40 csrno=0 poolg=1047 spok=1047`，`(core,cell)` 批数 = **1064**（= `cmp`）。

| 计数器 | 总数 | /批(1064) | /查询(7585) | 说明 |
|---|---|---|---|---|
| **TRACKED** | **137 883** | 129.6 | **18.18** | 全部被跟踪的向量 op |
| `fam:Adds` | 31 459 | 29.6 | 4.15 | 其中 **2×7585 = 15 170 是 L5431 的距离链**（每条查询恰在一个批里） |
| `fam:Add` | 9 998 | 9.4 | 1.32 | |
| `fam:Duplicate` | 7 871 | 7.4 | 1.04 | |
| `gmsk` | 7 585 | 7.1 | 1.00 | L5504，逐查询，**不可动** |
| `gath` | 5 148 | 4.8 | 0.68 | 池填充 |
| `mrg` | 3 721 | 3.5 | 0.49 | |
| `fam:Mul` | 2 368 | 2.2 | 0.31 | |
| `fam:Muls` | 2 334 | 2.2 | 0.31 | |
| `fam:Sub` | 1 607 | 1.5 | 0.21 | |
| `fam:Maxs`/`Mins` | 1 527 / 1 527 | 1.4 | 0.20 | |
| `s32` | 1 167 | 1.1 | 0.15 | |
| `cmp` | 1 064 | 1.0 | 0.14 | L5491，已整格 |
| `castf` | 120 | 0.1 | 0.02 | |
| `bar` | 60 387 | 56.8 | 7.96 | 屏障（v2587 已闭） |

**可合并份额**：`2·nb − 2 = 12.34 op/格 = 1.72 op/查询 = 1.72 / 18.18 = 9.5 %`。
（brief 的「9.4 op/查询」是**把整格工作量算到一条查询头上**的另一个口径；本包实测 18.18，其中 L5431 只占 2.00，即 **11.0 %**。⇒ 「9.4 → ~1.3」在父包上不存在，因为父包的查询循环内**已经只有 4.8 op/查询**，其余 13.4 是格常量工作，任何「同格铺宽度」都碰不到。）

---

## 4. 算术天花板（按 brief 自己的计价律）

3014 cycle/查询 ÷ 18.18 op = **165.8 cycle/op**（= 73 发射 + ~93「实现成本」，与 brief 的 23 %/59 % 分解自洽）。

| 项 | cycle/查询 | 备注 |
|---|---|---|
| 毛收益：1.72 op × 165.8 | **−285** | 假设合并**完全免费**（物理上不成立） |
| 税 ①：`idxB` 每格重建（1 `Duplicate` + ⌈log₂nb⌉≈3 `Adds`） | +93 | 4 op/格 |
| 税 ②：2 次 `Gather(yrep)`（每格每维 1 次） | +46 | 0.28 op/查询 |
| 税 ③：`Gather` 的 lane 税（4w = 7 168 lane/格 @ 0.156） | +156 | 读+写各 2w |
| 税 ④：点侧广播（池在填充期复制，+2w lane） | +78 | 否则再加 2 次 `Gather` = +46+78 |
| **净** | **−10 … −88** | ⇒ **0 … 12 µs，落在噪声里，正好卡在预登记 12 µs 判负线上** |

即使把 `idxA/idxB` 提到核外只建一次（需要 `as` 固定 256、`w ≤ 2048`、并把 32 KB 索引表 alias 进 `ppz`+`hits`），也只能把税 ① 省掉 ⇒ 净 ≈ −103 … −181 cycle/查询 = **14 … 25 µs**，仍**够不到 40 µs 命中线**（毛收益上限 39.6 µs）。

唯一能真正免费广播的原语是 Level-0 的 `srcRepStride = 0` / `Brcb`：
`Brcb(Brcb(yv, nb)) → [y0×64, y1×64, …]`，再 `Add(dst, pp, y64, mask=64, repeatTimes=nb, {src0RepStride:0, src1RepStride:8, dstRepStride:as/8})`，每维 4 条 op、**零 lane 税**。
但：① 本地 shim（`build/research/2dtile/shim2dt.h` 只有 `Duplicate/Adds/Muls/Maxs/Mins/Add/Sub/Mul/Cast/Gather/GatherMask/CompareScalar/Sort32/MrgSort`）**没有 `Brcb`、没有 Level-0 重载** ⇒ 门禁对它零校验力；② 父包 6417 行里**一条 Level-0 op 都没有** ⇒ 无「本仓真机跑过」的签名可抄，违 AGENTS §4(d) 与「API 签名逐字抄跑过的版本」。⇒ **这条路在本包的验证面之外，不许写进包。**

---

## 5. 判定与交付

**不成立，关闭「同格查询铺进向量宽度」这条。** 挡路的不是一处可以绕开的写法，而是三条叠在一起：

1. **L5429–5432**：`Adds` 的标量 `-y` **逐行变**。父包已经把 `Mul`(L5434)/`Add`(L5436)/`CompareScalar`(L5491)/`PIPE_ALL`(L5509) 全部压成整格一趟 ⇒ 只剩这一条还是逐查询。
2. **要压平它，两侧操作数都必须物化到 w lane**（`P_d[L % as]` 与 `Y_d[L / as]`），而本文件的 API 面里**没有任何免费广播**：`Duplicate`/`Adds` 是逐行的（nb 条），`Gather` 需要 w 长的字节索引表、且自带 4w lane 税。⇒ 省 1.72 op 要付 ≈1.9 op + 4w lane，**净收益在 ±12 µs 内**。
3. **份额上限**：可合并部分只占实测向量 op 的 **11.0 %**（1.72/18.18），毛收益 39.6 µs 已是理论上限，税后 <25 µs ⇒ 按预登记判据 `c4 省 < 12 µs ⇒ 判负`，最好情况也只是「未命中」，**不值得花一发**。

**未交付物**：`ops/radius/v2595-qtile7/` **没有创建** —— 按 brief「不成立 + 是哪一行挡着，比一个假包有用」，不为一条算不过账的路造包。父包 4 文件字节数/md5 未动（本文件是本次唯一写入，仅在 `build/qtile7/`）。
