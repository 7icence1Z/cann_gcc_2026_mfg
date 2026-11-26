# v838-nodry —— 删掉 v817 的「干跑校验」标量循环

**血统**：整目录复制自 `ops/radius/v817-f2i`（md5 `F74359088B773D3D0606A139C0D34505`、165080 B，8/8 本地 Pass、
判题机 precision 1 无 RE，`Cast<float→int32>` 真机可用已证）。
本包内核 md5 **`D7A72688EC00C3B237E16D2D88F714B6`**、**165332 B**（+252 B）。
**状态：未发炮**，无 sid；所有 µs 都是 `[UNVERIFIED]` 推算。

## 唯一变量（具体到行）
`op_kernel/radius.cpp` **L2083–L2083**（`RadiusCellExact` 的 fast path 开头）+ **L2097–L2097**（`if (pure)` 壳）
+ **L2078**（守卫加 `!a.ignSame`）+ **L2187**（`RadiusCellGroup` 哨兵 lane 毒化，见论证 6）：

| | 旧（v817） | 新（本包） |
|---|---|---|
| 每行代价 | `min(nh,k)` 次 `ids.GetValue(j)` = **V→S 阻塞读**（判题密度 ≈37 次/行） | **0 次**（`nh` 已由 `GatherMask` 一次给出） |
| 前缀判定 | 两段标量循环（探前缀 + 非纯前缀压缩） | `const int nacc = min((int)nh, kk)` |
| `ignSame` | 循环内逐条 `(int)v == i` 判 | 守卫 `!a.ignSame` ⇒ 开了就整段退回原标量路径（fail-closed） |
| 哨兵 lane | 靠逐条 `v>=0` 判掉 | 每格 ≤7 次 `SetValue` 把 `packed(0)` 尾巴毒成 `3.4e38`（⇒ `dist=+inf` 过不了掩码） |

## 为什么删了仍然逐字节等价（6 条论证）
1. **`-1` 只可能出现在 gather 输出末尾**：`ids` 是 `packed(3)[0..used)` 被掩码压实的产物；
   真 id 全在 `[0,end)`，`-1` 哨兵只写在 `[end,used)`（≤7 个 lane，`used=(end+7)&~7`）。
   `GatherMask` 按**源 lane 升序**压实 ⇒ 哨兵必然排在所有真 id 之后。
2. **调用方本来就填 `-1`**：`RadiusCellGroup` 末尾 `for j in [counts[q], k): o0=o1=-1`。
   而 `counts[q] = nacc = min(nh,kk)`，真 id 在 `[0, min(m,kk))`（m = 真实命中数 ≤ nh）
   ⇒ 哨兵落进的槽位**正好就是**本该填 `-1` 的槽位 ⇒ 逐字节相同。
3. **`nh ≥ m`**：`m` 个真命中一定通过掩码（它们的 `dist ≤ r2` 本来就成立）⇒ 不会漏命中。
4. **`count == 0`（前缀条件）在判题形状下恒成立**：cells 臂每格候选 ≈ `n/nc`（c4 ≈ 250、c5 ≈ 760）
   远小于 `packet = 2048` ⇒ 每格只 flush 一次 ⇒ 该行的命中只可能写在这一次 flush 里。
   这一条只是"fast path 能触发"的前提，不满足就退回标量路径（守卫里写着）。
5. **`last`（最后一 slab）** 保证候选已齐；`pending += (nacc<kk)` 与标量路径的
   `pending += count<a.k` 在最后一 slab 上同效（此后 slab 循环本来就结束）。
6. **哨兵 lane 必须过不了掩码（本包第二处改动，是删除的前提）**：只把哨兵写成 `-1` 不够 ——
   fast path 对**每一个** gather 出来的 id（含哨兵）都写 `o0=i`，于是哨兵槽会变成 `(i,-1)`，
   而标量链 A 在那里写 `(-1,-1)`。**实测证据**：不做毒化的第一版在 `_suite_cells.py` 上
   5/8 FAIL（`c4like-k64`/`k128`/`d3-k32`/`c5like-f16-k64`/`f16-d2`），而
   `dense64`（行满）/`k8`/`ign-k16`（不走本路径）三个 PASS —— 与"只有稀疏行的尾槽会踩到"完全吻合。
   毒化后 `(3.4e38-ys)²` 溢出成 `+inf` ⇒ 哨兵不进 `ids` ⇒ `nh` 恰等于真命中数。

## fail-closed 守卫清单（任何一条不满足 ⇒ 走原标量路径，语义逐字节不变）
`last && count == 0 && !a.ignSame && (int)a.k <= 256` ＋ 两个目标基址 32 B 对齐（`p0/p1 & 31 == 0`）
＋ `nacc > 0` 才发 DMA（`nacc == 0` ⇒ 不写 GM、`counts[q]=0`，由调用方填满 `-1`）。

## 为什么不是已封方向
- 不是「造表向量化」（§0.5 第 1 条 4/4 RE）：没新增任何 int32 向量算术，`Cast` 顺序**逐字照抄 v817**。
- 不是「写端攒批/窗口化」（§0.5 第 4、§0.7 第 3 条）：落盘路径与 v817 一字不差（仍是 2×`DataCopyPad` + `MTE3_V`）。
- 不是「屏障/flush」（§0.5 第 3 条）：`PipeBarrier` 条数与位置不变。
- 纯删除：净 **-13 行代码**，体积 +252 B ⇒ 不触发「加代码税」。

## 预期增益（`[UNVERIFIED]`，写法 = 依据 + 反证条件）
依据：`v835-probe-nostore`（只删两行标量 GM 存）判题 c4 `659.090 → 641.510`（−2.7%）、c1/c2/c3 同向 −2~3%
⇒ **写回段实测只值 ≈2%**，`DECOMP` 的 56% 口径作废。既然写回只有 2%，cells 臂剩下的钱在
「精确复核 18% + 建候选 26%」里，而 **v817 的干跑循环**是精确复核段里唯一每行 37 次的
`GetValue` V→S 阻塞读链（≈24 cycle/次 ⇒ ~900 cycle/行）。判题 c4 每核每格 ~150 行
⇒ 数十万 cycle 级。
- **c4 `659 → ~530 µs（−19%）`**、**c5 `312.7 → ~255 µs（−18%）`**、c6 不进 cells 臂 ⇒ **不动**。
  c1/c2/c3/c7/c8 走 grid/标量臂 ⇒ 不动（`RadiusQueryCells` 前置门也不变）。
- 反证条件：若 c4 只掉 <3%，说明 `GetValue` 链不是瓶颈（V→S 已被 `GatherMask` 的 `nh` 摊掉）⇒ 本机制作废。

## 预登记判据（先写死，按它回滚）
1. `build/_suite_vec.py` ⇒ **`RESULT: PASS (0 / 29)`**；`build/_suite_cells.py` ⇒ **`RESULT: PASS (0 / 8)`**。
   ⚠️ 两个套件只证**语义**，不证并发/对齐/性能；**不许**把 PASS 说成"真机可用"。
2. 反向验证：`ops/radius/v838b-sabotage`（同生成器 `--sabotage`，只把 `Duplicate` 的 `i` 换成 `i+1000000`）
   必须让 `_suite_cells.py` **FAIL**。FAIL 不了 ⇒ 新路径没被执行 ⇒ 本包 PASS 是假读数，整包作废。
3. 发炮读数：**c4 ≤ 560 µs 才算兑现**；`> 620 µs` ⇒ 回滚，不叠加第二发。
4. 若 **Runtime Error** ⇒ 立刻回滚（最可疑点：`nacc` 非 8 倍数时 `DataCopyPad(nacc*8)` 与
   `Cast(...,nacc)` 的尾部 32 B 粒度；这两处在 v817 里本就是按 `nacc` 变量写的，只是如今 `nacc` 不再恒等于命中数）。
