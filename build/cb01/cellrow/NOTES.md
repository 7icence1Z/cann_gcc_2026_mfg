# cellrow — 修 `v1280-cellrowdma`（RadiusCellExact 整行批量落盘）

开始时间 2026-11-26 02:0x。本文件滚动追加，只记事实与判据。

## 0. 现场（用户给的读数，2026-11-26 02:0x）

待修包：`ops\radius\v1280-cellrowdma\op_kernel\radius.cpp`（138 717 B）
基线包：`ops\radius\v940-c2vec\op_kernel\radius.cpp`（134 063 B / 2 201 行 / md5 `3FDCDA816CE866E4E122719D2524F237`）

门禁：`_suite_vec` 29/29 PASS、`_suite_seg` 13/13 PASS、`_prefire_check` 0/0 PASS；
`_suite_cells` FAIL 3/8，`_golden_cmp v940 v1280` FAIL 同 3 例，`v1032_pc 40` FAIL 同 3 例。

## 1. 要修的 3 个失败用例（逐字抄自用户）

| 用例 | 失败位置 | 备注 |
|---|---|---|
| `cells-c5like-f16-k64` | `@offset 7875` | fp16 档 |
| `cells-c5like-f16-d2`  | `@offset 257`  | fp16 档、D=2 |
| `cells-ign-k16`       | `@offset 25`   | `ign=T, same=T`；int64 元素**低字节**错 |

`@offset 25` ⇒ int64 数组里第 3 个元素（字节 24..31）的**最低字节**错 ⇒ 值域只差 1 个 LSB 量级，
最像「下标那一路的 `Cast` 结果不对」或「`ignore_same_index` 命中下标语义与基线不一致」。

## 2. 第一个假设（H1）

**H1（fp16 两例 + ign 一例共因）：整行落盘快路里 `ids`/`wr` 那一路的 dtype 与 rounding 与基线不同。**

具体：`Duplicate<int32_t>(t, -1, 2k)` 铺的是 int32 `-1`，按 int64 读 = `-1`（v626 生产写法，OK）；
但**真命中下标的写法**是 `Cast(u.i32 → u.i64, RoundMode::CAST_ROUND, wr)`。
- 若 `u.i32` 承载的是「槽号 / 点号」而基线走的是标量 `SetValue(int64_t)`，两者在
  `ignore_same_index` 下**值域可能差一个偏移**（基线写的是 `j`，快路写的是 `j` 还是槽位 `c`）；
- fp16 档多一层风险：`Cast` 的 `RoundMode` 在 half 参与时是否仍逐元素精确（`wr` 个元素的尾部
  未对齐 32 B 部分是否被多写/少写），以及 `wr` 是否等于「本 packet 实际命中数」而不是「槽位容量」。

⇒ 先按 H1 读代码核对三处：`ids` 的定义与 dtype、`wr` 的来源、`Cast` 的源/目的 tensor 与元素数。

## 3. 「不可救」的判据（预登记，先写下再干活）

**若 X 成立，我承认这个设计不可救**：

> **X**：整行落盘快路要正确处理 `-1` 与真命中下标，**必须**依赖下列任一条本仓已证不通的东西：
> (a) `Cast<int32→int64>` 处理**负数**（本仓只在非负值上证过，符号扩展未证）；
> (b) `Duplicate<int64_t>`（真机不支持）；
> (c) 或者反过来，`-1` 只能靠标量 `SetValue` 逐槽写 ⇒ 修回量 = Θ(k) 而不是 ≤3 个槽
>     （32 B 落点墙允许的常数），于是快路本身退化成「每条查询 k 次标量 UB 写 + 一次 DMA」，
>     而它替换掉的是「2k 次标量 GM 存」—— 若 UB 标量写被 GM 存便宜得不够多到这个量级，
>     这个设计在**性能上**也不可救。
> (d) 另外：若 `u.done` / `u.chk` 确实落在 `plane(0)` 的 8 KiB 死区、且被 `RadiusCellLoad`
>     整块重写踩掉，且**无法**在不加新 UB 变量、不改 plane 布局的前提下躲开 ⇒ 也不可救。

其中 (a)(b) 是语义死，(c)(d) 是结构/性能死。任一条成立我就报「不可救」并给证据。

---

## 4. 结构结论（lead 要求，改代码**之前**先写下；行号 = 修好后的 `radius.cpp`）

**一句话**：`out` 是 **planar `(2, E)` int64**，不是交错 `[M,K,2]` —— `o1` 就是 `o0` 平移 `E = m*k` 个元素，
所以每行是**两条互相独立的连续 `k*8` B 流**，`DataCopyPad(..., {1, k*8, 0,0,0})` 逐平面写是合法的（无 stride=2 问题）。

依据：题面 `data/statements.md` **L269**「`out | (2, E) | int64`」；内核 **L2086**
`args_.o1 = args_.o0 + args_.m * args_.k;  // C8: row1 起点`；行内槽位起点 **L1744**
`slot=(epoch+u.rows.GetValue(first+q))*a.k`（两平面同 `slot`）。

**带宽复述（已按 lead 2026-11-26 02:1x 的更正口径降级）**：判题机逐项账（`build/cb01/qvs/REPORT.md` §1.3）里
「逐命中 2 次标量 GM 存」只值 **39.3 cycle/查询 = c4 机身 1635 的 2.9%**（单价 0.53 cycle/次，`v860`）；
`DECOMP_1124` 的「56% / 24 cycle/次」是千域云 910B2 稀疏 fixture，**不许搬到判题机**。
⇒ 本包天花板 = c4 `1635 → 1596 cycle` ⇒ `585 → 571 µs` ⇒ 单格 +0.19 分 = **均分 +0.024**。
本包只做「最小改动让 3 例过」，不做任何扩张。

## 5. 修法与根因（两个，都在新机制里；向量算术与题面语义零改动）

### 根因 ①：`done` 落在 `plane(0)` 的「死区」里，被每个 packet 整块重写踩掉
- `RadiusCellUB` L1429：`plane(d) = LocalTensor<float>(VECCALC, (16+8*d)*1024, slab)` ⇒ **`plane(0)` = 字节 16384..24576**。
- `RadiusCellLoad` **L1484**：`Gather(u.plane(d), u.raw, u.stride, 4u*d, bulk)` —— 每个 packet 都把 `plane(0)` 的
  **整整 8 KiB 重写**。
- 旧代码把 `done` 放在 `16*1024+1024+2048+2048 = 21504`（512×int32 = 21504..23552），**正好在 16384..24576 里**
  ⇒ 每 packet 过后 `done[q]` = 某个坐标的 bit 型（通常 ≠ 0）⇒ 组末尾（**L1743**）
  `if (u.done.GetValue(q)) { continue; }` 误跳过 −1 回填 ⇒ 那些槽位保持 GM 初值 **424242**。
- 实测（`build/cb01/cellrow/an.py` 对旧 dump）：`cells-ign-k16` 有 **120 716 个元素 `A=-1, B=424242`**，
  横跨 14 139 行；B 的 plane0 里 `424242=60 358` 个。
- **修**：`done` 移到 counts 之后 —— **L1459** `170*1024+6144+512*4`（180224..182272），
  静态断言 L1463 同步为 `... +512*4+512*4 <= 192512`（那一行本来就为这段预留了空间）。

### 根因 ②：快路 `continue` 前漏了 `pending` 记账 ⇒ 组内 `break` 提前截断扫描
- `pending` 的原义 =「本组还有没填满 k 的查询」；`RadiusCellExact` 返回它，`RadiusCellGroup` **L1736**
  `if (!RadiusCellExact<...>(...)) { break; }`。
- 旧代码在快路里 `counts/done` 写完直接 `continue`（L1650-1651），**没有 `pending +=`**；标量路 **L1668** 有。
  ⇒ 只要某个 candidate 窗口里**所有**查询都走快路，`pending==0` ⇒ `break` ⇒ **后面所有 slab 的命中全丢**。
- 实测：丢的槽位全是**高位点号**（fp16 两格：`60326 / 59574 / 59700 / 60193 / 61029 …`，即 break 点之后的 slab）；
  `cells-c5like-f16-k64` 共 44 个元素、`cells-c5like-f16-d2` 共 1 028 个元素，全部是 `id → -1`。
  fp32 四格不掉，是因为它们的候选窗口直到**最后一个 slab** 才满（`n=20000`），`break` 落在循环末尾（无影响）。
- **修**：**L1656** `pending += (wr < a.k);`（与标量路 L1668 `pending += count < a.k` 同义）。

证据（`build/cb01/cellrow/dbg2.py`，插桩 + 计数器，仅本地 CPU 桩）：修前 `cells-c5like-f16-k64`
`exact_calls=40 break_cnt=40`（每组的第一次 Exact 就 break）；修后 `A==B`，`break_cnt=0`，
`scalar_ev=385`（= 快路之后仍按标量追加的查询数，正是被救回来的那些行）。

## 6. 七道门的读数（全部本机、纯 CPU 桩；本机无 NPU、无判题额度）

| 门 | 读数 |
|---|---|
| `_suite_vec.py` | **PASS 29/29** |
| `_suite_cells.py` | **PASS 8/8**（修前 5/8） |
| `_suite_seg.py` | **PASS 13/13** |
| `_golden_cmp.py v940-c2vec v1280-cellrowdma` | **PASS 8/8 逐字节相同**（修前 3 例不一致） |
| `v1032_pc.py v1280-cellrowdma 40`（bn=40 判题拓扑） | **PASS 8/8** |
| `_prefire_check.py ops\radius\v1280-cellrowdma --parent=ops\radius\v940-c2vec` | **PASS 0 err / 0 warn**（差分 75 行） |
| `hostwin\host_syntax_check.py` | **HOST SYNTAX PASS** |

终局内核：`ops\radius\v1280-cellrowdma\op_kernel\radius.cpp`
**139 509 B / 2 262 行 / md5 `E8B0BE9D1C7F54C0FAB1E1367A0A3152` / `\r\n`=0 / 裸 `\r`=0 / 控制字符=0**
（父包 `v940-c2vec` md5 `3FDCDA816CE866E4E122719D2524F237` 未动）。

## 7. 覆盖率（这条快路**到底有没有真跑**；计数来自 `dbg2.py` 的插桩，只是本地桩，不是性能读数）

`bn=1`（默认门禁拓扑）：

| 用例 | `RadiusCellGroup` 组 | `slab` 迭代 | `fast_dma`（= 整行落盘次数） | 其中满 k / 部分 / 空行 | 结论 |
|---|---|---|---|---|---|
| cells-c4like-k64 | 80 | 800 | **6000/6000** | 0 / 6000 / 0 | 每查询都真跑 `DataCopyPad`×2 |
| cells-c4like-dense64 | 45 | 126 | **6000/6000** | 6000 / 0 / 0 | 100%，且 `break` 合法（全满） |
| cells-c4like-k8 | — | — | **0** | — | **groups 臂根本没进**（k=8 门）⇒ 这格 PASS 对该快路零覆盖 |
| cells-c4like-k128 | 80 | 960 | **6144/6144** | 0 / 6144 / 0 | 100% |
| cells-c4like-d3-k32 | 80 | 800 | **6000/6000** | 0 / 1404 / 4596 | 100%（76% 是写整行 −1） |
| cells-c5like-f16-k64 | 40 | 1200 | **5415**（>5100，315 次二进宫：先 wr=0、后有命中再写） | 0 / 2871 / 2544 | 100%（修 ② 之前这格掉 44 个槽） |
| cells-c5like-f16-d2 | 40 | 1200 | **5100/5100** | 4584 / 516 / 0 | 100% |
| cells-ign-k16 | 83 | 830 | **839/20000 = 4.2%** | 839 / 0 / 0 | 见下：`ignSame` 让 19 161 条查询自动退回标量路 |

`cells-ign-k16` 为什么只有 4.2%：`ignSame` 下自检要求「本查询自己的点在候选表里必须被剔除」，
而 `i` 自己距离为 0 ⇒ 恒命中 ⇒ 只要它落在前 `wr` 个命中里就 `ok=0`。只有「先填满 k、`i` 落在 k 之后」的
839 条能走快路（`fast_fullk=839` 与 `rej_ign=19 161` 对得上）。
⇒ **这条快路在 `ignore_same_index` 用例上几乎不兑现**，这是机制层的上限，不是 bug（记在此，供 lead 判值）。

`bn=40`（判题机拓扑，每核计数器）：

| 用例 | Σnq（应 == m） | 有快路的核 | 每核 fast / q 抽样 |
|---|---|---|---|
| cells-c4like-k64 | 6000 = m ✓ | **40/40 = 100%** | 173/173, 145/145, 125/125, 151/151 … |
| cells-c5like-f16-k64 | 5100 = m ✓ | **40/40 = 100%** | 208/142, 165/165, 139/139, 184/124 … |
| cells-c5like-f16-d2 | 5100 = m ✓ | **40/40 = 100%** | 143/143, 134/134, 137/137 … |
| cells-ign-k16 | 20000 = m ✓ | **40/40 = 100%**（但每核仅 4%~6% 查询走快路） | 18/729, 19/479, 26/480 … |

⇒ 没有「某些核一次都不跑」的失败模式（AGENTS ⑳ 的情形不成立），但也**没有** `ok=1` 的随机性 —— 快路判定是
数据依赖的确定性分支。

## 8. 结论与未验部分

- **值不值**：按 lead 的判题机口径，本包上限 **+0.024 均分**（c4 585→571 µs、c6 同理）。它现在的价值是
  「把一条合法的整行 `DataCopyPad` 写端形状留在基线里」，给下一步 Q=8（8 行一次 4 KB DMA）当零件。
- **[UNVERIFIED]**：以上全是 CPU 桩读数，**没有任何真机/判题机读数**；`Cast<int64_t,int32_t>` 的有符号扩展、
  `DataCopyPad` 的 32 B 粒度、`MTE3_V` 同步在真机上的行为仍未被本机验证。
  反证条件：若真机 8 格出现 WA/RE，或 c4 `≥ 560 µs` 且 c6 `≥ 370 µs`，则这条写端不是瓶颈（与预期一致但未验）。
- `u.chk==2` 的 fail-closed 在本机桩上从未触发（`chk2_set=0`，8 例全 0）⇒ 真机若不支持该 `Cast`，
  8 格会整体退回标量老路（届时本包等价于 `v940` + 一点死重）。
