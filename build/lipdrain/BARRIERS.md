# BARRIERS —— 格末 `PipeBarrier<PIPE_ALL>`（父包 `v2571-yub` L5652）到底在等谁

> 交办第 1 步的交付物：**逐个**列出这道闸在等什么、预取的 9 条 `DataCopyPad` 发在哪、格首那道闸的第一个读者是谁、
> 以及"拆掉之后谁能读到半成品"的全表（每条判 RAW / WAR / RAR / WAW）。
> **本步结论先行**：① 这道闸**唯一**真依赖是 `u.qcb`/`u.qif` 的 **S 读 → MTE2 覆写 WAR**，可以窄化成 `S_MTE2`；
> ② **无人**会读到半成品（含预取槽 —— 它的第一个读者在下一格的全屏障之后）；
> ③ **但**拆掉它对"预取跨格"**一点用也没有** —— 同一批里 **L5509 / L5540 / L5628 三道全屏障在它前面**已经把预取的
> MTE2 排空了 ⇒ 交办前提"格末这道闸把预取排空"**不成立**。判据见 §6，实测计数见 `PROBE.log`（槽 2 = 1017/1017）。
> 行号一律是**父包** `ops/radius/v2571-yub/op_kernel/radius.cpp` 的（本包行号偏移见 `differ.py` 输出）。

## 1. 判题 c4 形状下一格（cell）里的全屏障普查（按执行顺序）

一格 = `for (int32_t c = cB; c < cE; ++c)`（L5108）的一次；c4 口径 `al64 ≤ 320 < halfP = 2048`、`qn ≈ 7.17`、
`qblk = 128` ⇒ **每格恰好一个 `qp` 块、一个 `while (q < qm)` 块**（下面 5 道闸每格各执行 1 次）。

| # | 行 | 闸 | 位置语义 |
|---|---|---|---|
| ① | L5301 | `PipeBarrier<PIPE_ALL>` | 格首：本格池面（装填 / 预取搬运）**全部 MTE2 落地** → V 读池 |
| ② | L5322 | `PipeBarrier<PIPE_ALL>` | 查询块 DMA（`u.qcb` ×2/×3 + `u.qif`）落地 → 标量 `GetValue` |
| ③ | L5376 | `PipeBarrier<PIPE_ALL>` | 预取投毒（4 条 `Duplicate`）→ 预取的 9 条 `DataCopyPad`（**V→MTE2**） |
| ④ | L5509 | `PipeBarrier<PIPE_ALL>` | batched 距离链 + `GatherMask` 完 → 整批一次 **V→S**（`nhv[]` 可见） |
| ④' | L5540 | `PipeBarrier<PIPE_ALL>` | （非 `spOK` 的 qsArm 路）同上，逐查询一次 |
| ⑤ | L5628 | `PipeBarrier<PIPE_ALL>` | 批内 S 写 `rw` / V 写 `row32` → `Cast(row64)` 与写回 DMA 读 |
| ⑥ | L5648/49 | `SetFlag/WaitFlag<MTE3_V>` | 写回 MTE3 读完 `row64` → 下一格 V 可覆写 |
| **⑦** | **L5652** | **`PipeBarrier<PIPE_ALL>`** | **本次要拆的：`qp` 块的最后一道闸（= 格末）** |

⇒ **关键**：预取（发在 ③ 之后）到 ⑦ 之间，还夹着 ④/④' 和 ⑤ **两道全屏障**。见 §6。

## 2. L5652 在等谁（按管道逐条，c4 口径）

| 管道 | 此刻在飞/未完成的指令 | 有没有"等一下"的必要 | 依据 |
|---|---|---|---|
| **S** | 本批标量读 `u.qif.GetValue`（L5511 / L5636）、`GetValue` of `u.cTot/hits...`；GM 标量存 `pCN[qi]=…`（L5519/L5625）；`RADIUS_ROWSCAL` 的 `row32.GetValue`（L5638，仅 `kW`） | **读**：下一批 L5316-5321 的 `DataCopyPad(u.qcb[…])` / `u.qif` 会**覆写同一块 UB** ⇒ 必须等（**WAR**）。**写**：`pCN` 是 GM 标量存，地址与任何 DMA 目标不相交 ⇒ 不必等 | `u.qcb`/`u.qif` 是**格内唯一**被 S 读、又被 MTE2 重写的缓冲 |
| **MTE2** | ① 本格预取的 9 条 `DataCopyPad`（写 `[halfP, pcap)` 的池面）；② 没有别的（`u.qcb` 那批已在 L5322 落地） | **不必等**：它们在 `[halfP, pcap)`，本格无人读；**第一个读者是下一格 L5305/5306 的 `Adds`**，它在下一格 L5301 之后 ⇒ 已由 ① 覆盖 | 见 §4 |
| **MTE3** | 写回 `DataCopyPad(gO1[qi*kk], u.row64()[…])`（L5644）或 `gST`（L5642） | **不必等**：L5648/49 的 `MTE3_V` 已把 MTE3 读到 `row64` 这件事排在下一格 V 写之前；目标 GM 区与下一次 MTE2 **不相交** | `gO1`/`gST` 是输出；下一次 MTE2 只读 `gQX/gQY/gQJ/gSX/gSY/gSJ` |
| **V** | `Cast(u.row64(), u.row32)`（L5630）；之前的 `CompareScalar/GatherMask/Duplicate` | **不必等**：同管道按序；且它们的下游（写回 DMA）已有 `V_MTE3`（L5633/34） | — |
| **标量 GM 存** | `pCN[qi]`（L5519/L5625） | 不必等 | 地址不相交 |

## 3. `u.qcb` / `u.qif` 的边界（唯一真依赖的完整链）

```
写：L5316  DataCopyPad(u.qcb[0],            gQX[qbase], qm*4)      ┐
    L5317  DataCopyPad(u.qcb[qblk],         gQY[qbase], qm*4)      │ 下一批 / 下一格的 MTE2 覆写
    L5319  DataCopyPad(u.qcb[2*qblk],       gQZ[qbase], qm*4) DD=3  │
    L5321  DataCopyPad(u.qif,               gQJ[qbase], qm*4)      ┘
落地：L5322  PipeBarrier<PIPE_ALL>            ← ②：写→读（RAW）由这道闸保证
读：  L5430  u.qcb.GetValue(...)  (距离链的 x)   L5455  u.qcb.GetValue(...)  (y)
      L5511  u.qif.GetValue(q+tq) (spOK 写回)    L5636  u.qif.GetValue(q+tq) (写回)
      L5524  u.qif.GetValue(q+tq) (qsArm 路)     L5711+ (stub 路：`qcb.GetValue` ×2/×3 + `qif`)
重写：回到 L5316-5321（下一个 qp 块；c4 上是**下一格**）
```

⇒ **`S 读 → MTE2 写` 的 WAR 横跨格边界**，中间**只有** L5652 这一道闸（L5322 在**本格**读之前，管不了**下一格**的写）。
这就是父包把全屏障留在格末的**唯一**理由。

## 4. 预取的 9 条 `DataCopyPad`：发在哪、写哪、谁读

发射点（父包 L5371-5390，`if (qp == 0 && dblOn)` 内）：

| 项 | 值 |
|---|---|
| 判定 | `preal > 0 && pal <= halfP`（c4：`pal = al64 ≤ 320 ≤ 2048` 恒真） |
| 槽 | `slN = halfP = 2048`；第 `s` 个 run 写 `[2048 + pwr, 2048 + pwr + ccnt)`，`pwr` 累加 `(ccnt+7)&~7` |
| 命令数 | `3 run × (ppx, ppy, ppj)` = **9 条**（`DD == 3` 时每 run 多一条 `ppz` ⇒ 12 条） |
| 前置 | L5376 `PipeBarrier<PIPE_ALL>`（③：4 条 `Duplicate` 投毒 **V 写** → **MTE2 写**，WAW） |
| 记录 | L5389 `pfC = nc;`（下一格靠 `pfC == c` 认领） |

**读者（全仓只有这一处）**：L5305 `if (pfHit) { Adds(u.ppx, u.ppx[halfP], 0.0f, al); … }` —— 即**下一格**、
且**在下一格 L5301（①：`PIPE_ALL`）之后**。`[halfP, pcap)` 在**发出格内没有任何读者**：
本格的排池 `RadiusSortPoolG`（L5312）、距离链（L5491+）、`GatherMask`（L5504/L5537）、写回 —— 全在 `[0, al)`、`al ≤ al64 < halfP`。

⇒ **结论**：预取槽 `[halfP, pcap)` 的"落地"责任**只在下一格的 ① 上**；⑦ 对它是**冗余**的。

## 5. "拆掉 ⑦ 之后，谁能读到半成品"—— 全表

| # | 半成品 | 谁可能读它 | 竞争型 | 拆掉 ⑦ 后是否暴露 |
|---|---|---|---|---|
| A | `u.qcb` / `u.qif`：本批标量读还没回来，MTE2 就开始写 | 下一格 L5316-5321 的 `DataCopyPad` | **WAR（S→MTE2）** | **会** —— 这是唯一一条。本包窄化成 `SetFlag/WaitFlag<S_MTE2>`（L5675 那处） |
| B | 预取槽 `[halfP, pcap)`：9 条 MTE2 未落地 | 下一格 L5306-5309 的 `Adds`（V 读） | RAW（MTE2→V） | **不会**：读点在下一格 L5301（①）之后 |
| C | 预取槽 `[halfP, pcap)`：上一次预取未落地 | 下一次预取的 4 条 `Duplicate` 投毒（V 写，`[halfP, halfP+pal)`） | WAW（MTE2→V） | **不会**（稳态）：中间有下一格 L5322（②）全屏障；**边界情形见 §7** |
| D | `u.row64`：写回 MTE3 还在读 | 下一格 `Cast(u.row64(), u.row32, …)`（V 写） | WAR（MTE3→V） | **不会**：L5648/49 `MTE3_V` 在本格内已挡 |
| E | `u.row32`/`u.dd`/`u.msk`/`u.hits`：V 写 | 下一格 V 覆写 | WAW（V→V） | **不会**：同管道按序 |
| F | `u.spA/u.spB`（`qsArm`） | 下一格 L5312 `RadiusSortPoolG` | RAW（V→V） | **不会**：同管道按序 + 有 ① |
| G | `pCN[qi]`（GM 标量存） | 无（跨核由最外层 `SyncAll` 收口） | — | **不会** |
| H | 输出 `gO1`/`gST`（MTE3 写） | 无（本核不读自己的输出） | RAR/WAW | **不会** |
| I | 全局与下一格 `gQX/gQY/gQJ` 的读（MTE2 读） | 本格无写 | RAR | **不会** |

⇒ **"谁能读到半成品"= A 一条，而且它是 `u.qcb`/`u.qif` 的事情，与预取无关。**
用 `S_MTE2` 窄门替掉全排空（对 A）后，**B/C/D/E/F 六条一条都不暴露**（B 靠 ①、C 靠 ②、D 靠 `MTE3_V`、E/F 靠同管道序、G/H/I 无竞争）。

## 6. 决定性的反证：预取在 ⑦ **之前**就被排空了

`pfC = nc` 在 L5389 置位后，到 ⑦ 之间执行到的是：

```
L5371-5390  预取 9 条 DataCopyPad 发出          (MTE2 开始飞)
L5433/5435/5436/5478-5500  一批 PipeBarrier<PIPE_V>()      ← 只管 V
L5491       CompareScalar / L5500 Duplicate / L5503-5508 GatherMask  (V)
L5509       PipeBarrier<PIPE_ALL>()   ← ④  **第一道全屏障：MTE2 在这里被排空**
L5510-5525  标量写回（Cast + pCN + GetValue）
L5540       PipeBarrier<PIPE_ALL>()   ← ④'
L5628       PipeBarrier<PIPE_ALL>()   ← ⑤  **第二/三道全屏障**
L5648/49    SetFlag/WaitFlag<MTE3_V>
L5652       ← ⑦（本包要拆的）：到这一步预取的 MTE2 **早已落地**
```

⇒ 交办前提"**格末全排空把预取暴露成串行延迟**"**不成立**：真正决定预取飞行窗口的是 **④ L5509**，
而从预取发出到 ④ 之间**只有距离链**（c4 上 ≈ `nb` 条查询 × ~10 条向量 op）。把 ⑦ 换成窄门，
**预取的到达时刻一个 cycle 都不会变**（探针槽 2 = 1017/1017 = 每一条预取都在发出格内、且在 ⑦ 之前落地）。

**要让预取真的跨格**，必须同时窄化 ④/④'/⑤ —— 而这三道的语义是 **V→S**（`nhv[]` / `rw` 可见），
其中 ⑤ 正是 `v2592-celldrain` 试过的那一道（判题 **c4 +8.524 µs**），④ 是 `v2088` 试过的"V→S 合并"（+13.4 µs）。
⇒ **"跨格预取重叠"这条线在本机上没有出口**，见 `NOTES.md` 的预登记判负。

## 7. 剩下的唯一真实竞争（c4 打不到，但换 shape 会）

`pfC` 只在"本格被 `pfHit` 认领"（L5165 `pfC = -1`）或"本格发了新预取"（L5389）时改写；
而 `if (qn <= 0) { continue; }`（L5114）**在 L5164 之前**就跳过了 —— 若目标格被跳过：

```
格 c   发预取 → pfC = c+1
格 c+1 qn == 0 ⇒ continue（pfC 仍 = c+1，那条 MTE2 无人认领）
格 c+2 al > halfP（c4 不可达：al64 ≤ 320 < 2048；c5 的 al = 2176 可达）
       L5193 Duplicate(u.ppx/ppy/ppz/ppj, …, al) 覆写 [0, al) ⊃ [halfP, al)   ← V 写
       vs 那条还在飞的 MTE2 写 [halfP, pal)                                ← **同址 WAW**
```

父包靠 ⑦ 顺带挡住；拆掉 ⑦ 后必须在格首补一道**只在失配时执行**的排空。
本包的做法（L5179）：`if (pfC >= 0 && !pfHit) { PipeBarrier<PIPE_ALL>(); }` —— 稳态零指令，
c4 上 `pfHit` 与 `pfC == -1` 覆盖全部格 ⇒ 探针实测执行 **0** 次（见 `PROBE.log` 槽 3 与 cells 等式）。

## 8. 本地门禁的硬约束：桩里没有 `HardEvent::S_MTE2`

- `build/research/2dtile/shim2dt.h` L65：`enum class HardEvent { MTE2_V, V_MTE2, MTE3_V, V_MTE3, V_S, S_V, MTE2_MTE3, S_MTE3, MTE3_S }` —— **9 个值，无 `S_MTE2`**；
  `build/v2202_suite/shim_sort.h` 只补了 `#define MTE2_S MTE2_MTE3`（等值别名，桩里不断言语义）。
  两个文件**都冻结**，本包一个字节没改。
- 真机有：`refs/others/code/op_kernel/MoeDistributeDispatchV2…`（一份**已提交**的算子）
  `mtc: statusFp32Tensor_.GetValue(0); SyncFunc<AscendC::HardEvent::S_MTE2>();` —— 与 `MTE2_S` 成对使用。
- ⇒ 本包的写法：`#if defined(V2202_SHIM_INLINED)` 走 `PipeBarrier<PIPE_ALL>`（桩下语义等价，桩的 `SetFlag` 本来就只计数），
  `#else` 走 `SetFlag/WaitFlag<HardEvent::S_MTE2>(0)`。`V2202_SHIM_INLINED` 只由 `run_suite.py`/`c4sel_count.py`/探针 TU 定义 ⇒ 真机必走 `S_MTE2` 分支。
- 探针 TU 为了**编译真机分支**，只在**内存里**给桩的枚举补一个 `S_MTE2 = 9`（`probe_lipdrain.py`，不落盘、不碰冻结文件），
  然后 `#undef V2202_SHIM_INLINED` 再拼内核 ⇒ 真机分支的语法与行为在本地**跑过一遍**。
