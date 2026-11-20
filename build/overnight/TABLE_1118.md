# 04 Radius —— 54 炮读数事实表（TABLE_1118）

> 📌 **时效声明（2026-11-18 14:1x 加；正文一字未改）**
> 本文是 **11-18 05:4x 的「54 炮读数事实表」** 的快照，**不是现状**。
> 现状只看三处：[`AGENTS.md`](../AGENTS.md) 顶部 🟢 块 · [`build/anchor/ANCHOR_REPORT.md`](../build/anchor/ANCHOR_REPORT.md) §13–§15 · [`build/shotlog.tsv`](../build/shotlog.tsv)。
> 本文**仍然有效**的部分：前 54 炮的逐炮三要素与语义格（S6）标注 —— 现在是 78 炮，以 `build/shotlog.tsv` 为准。
> 全量文档索引（哪些活的、哪些只是历史）：[`build/DOCS_INDEX.md`](../build/DOCS_INDEX.md)。

> **本文件只做事实转录**：不做语义推断、不写结论。
> 数据源（冲突时以台账为准）：① `build/shotlog.tsv`（唯一权威台账）→ ② 各包 `ops/radius/<变体>/NOTES.md` 的 `## 5.` / `## §5` 小节 → ③ `build/overnight/FIRE_1118.md` 的 `### §4.x` 小节。
> 口径：时间照抄台账（+08:00）；**precision 逐字符照抄**，不四舍五入、不做 `×160` 换算；µs 照抄三位小数；台账里没有读数就写 `-`。
> `§5` 的判定：`NOTES.md` 里**编号为 5 的二级小节**（`## 5.`、`## §5`、`## §5 ……`）算"有 §5"；`## 预期与读法（S5）` 是发射前预登记，**不算** §5。
> 语义格一列只抄 `[S6] 实现语义 = ...` 的原字，或抄门禁原文的判定句（如 `S6 FAIL`、`没有任何一格逐元素全等`）；抄不到就写 `无门禁记录`。

## 表 1　逐炮读数（54 行，时间升序）

| # | 时间（+08:00） | 变体（台账原文） | sid | 用例 1 | 用例 2 precision | 用例 2 µs | 语义格（S6 报的名字） | 该炮的"唯一变量"（NOTES §1 / FIRE §4.x 标题抄录） | 备注 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 2026-11-17 00:30:39 | `v111-xbatch-skip` | `6afb2faf6bd0f9be37d4cffd` | Pass 56.324 µs | WA 0.3875 | 14.527 µs | 无门禁记录 | 批号按 `ptr_x` 找 + 剔除恢复成**全局** `j == i`（NOTES §1 标题） | — |
| 2 | 2026-11-17 01:00:59 | `v114-suffixskip` | `6afb36cb6bd0f9be37e1272b` | Pass 52.798 µs | WA 0.51875 | 13.020 µs | 无门禁记录 | v84 的窗（历史最好 0.66875）+ 全局剔除，这个组合从未被试过（NOTES §1 标题） | — |
| 3 | 2026-11-17 01:31:17 | `v116-suffixlocalj` | `6afb3de56bd0f9be37ed3663` | Pass 49.473 µs | WA 0.43125 | 10.053 µs | 无门禁记录 | v84 的窗 + `out[1]` 写**批内号**（残差只剩"写哪个号"这一个自由度）（NOTES §1 标题） | — |
| 4 | 2026-11-17 02:01:37 | `v118-ringsweep` | `6afb45016bd0f9be37f7fc76` | Pass 52.501 µs | WA 0.3875 | 12.110 µs | 无门禁记录 | 从本批起点起**环形扫**（`[px[b], n)` 后回卷 `[0, px[b])`）（NOTES §1 标题） | — |
| 5 | 2026-11-17 02:31:56 | `v120-yframej` | `6afb4c1c6bd0f9be370264e0` | Pass 42.641 µs | WA 0.38125 | 10.840 µs | 无门禁记录 | `out[1] = j - px[b] + py[b]`（把 x 批的局部号搬进 **y 批**的坐标系）（NOTES §1 标题） | — |
| 6 | 2026-11-17 03:02:15 | `v128-capfill` | `6afb53376bd0f9be370ccb3f` | Pass 50.192 µs | WA 0.33125 | 12.127 µs | 无门禁记录 | 压填充率：把每查询命中数从 K 压到 ~0.456K（NOTES §1 标题） | — |
| 7 | 2026-11-17 03:32:34 | `v117b-vec-suffix` | `6afb5a526bd0f9be37169ba3` | WA 0.95562 27.860 µs | - | - | 无门禁记录 | v84 的语义（后缀窗、不剔除、全局 j）+ Tier A 向量路径（NOTES §1 标题） | — |
| 8 | 2026-11-17 04:02:53 | `v115-suffixlocal` | `6afb616d6bd0f9be371fb5f9` | Pass 36.637 µs | WA 0.7 | 11.437 µs | suffix-attrlocal-global-scan | v84 的窗 + **批内号**剔除（分支 B 的下一枪）（NOTES §1 标题） | — |
| 9 | 2026-11-17 04:33:12 | `v133-vecsync` | `6afb68886bd0f9be37284270` | WA 0.95562 36.698 µs | - | - | 无门禁记录 | v84 的语义（后缀窗、不剔除、全局 j）+ Tier A 向量路径（NOTES §1 标题） | — |
| 10 | 2026-11-17 05:03:31 | `v135-fillprobe10` | `6afb6fa36bd0f9be3730ceb6` | WA 0.43563 11.300 µs | - | - | 无门禁记录 | 窗口 `[px[b], N)`（从本 batch 起点扫到数组末尾）（NOTES §1 标题） | — |
| 11 | 2026-11-17 05:33:50 | `v125-closedglobal` | `6afb76be6bd0f9be373938f2` | Pass 50.692 µs | WA 0.48125 | 9.855 µs | 无门禁记录 | 题面字面版：闭合批窗 + 全局 `j == i` 剔除（NOTES §1 标题） | — |
| 12 | 2026-11-17 06:04:09 | `v142-bygatedfull` | `6afb7dd96bd0f9be37419a14` | Pass 43.681 µs | WA 0.38125 | 9.743 µs | 无门禁记录 | **诊断探针（by 门控 + 全槽填充）**，永远不能当提交物（NOTES §1 标题） | — |
| 13 | 2026-11-17 06:35:22 | `v148-pyslice` | `6afb852a6bd0f9be374a0be7` | Pass 57.254 µs | WA 0.2 | 16.693 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v125-closedglobal` 逐字节相同，MD5 `321AFEFC`） | — |
| 14 | 2026-11-17 07:05:42 | `v150-fp16arith` | `6afb8c466bd0f9be37524ca8` | Pass 44.288 µs | WA 0.3 | 17.380 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 15 | 2026-11-17 07:36:01 | `v151-closedby` | `6afb93616bd0f9be375ac43a` | Pass 43.890 µs | WA 0.16875 | 11.583 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v125-closedglobal` 逐字节相同，MD5 `321AFEFC`） | — |
| 16 | 2026-11-17 08:06:20 | `v134-closedlocal` | `6afb9a7c6bd0f9be376398c1` | Pass 53.938 µs | WA 0.4375 | 16.197 µs | 无门禁记录 | 闭合批窗 + 批内号剔除（窗×剔除 2×3 表的最后一格）（NOTES §1 标题） | — |
| 17 | 2026-11-17 10:10:01 | `v153-batch-prefilter` | `6afbb7796bd0f9be378ec8f2` | WA 0.93604 36.661 µs | - | - | 无门禁记录 | 以 v115 为基线、只改 kernel：查询按 `ptr_y` 定批，扫描同批 `[px[b], px[b+1])`（NOTES 正文；该文件无小节标题） | — |
| 18 | 2026-11-17 11:31:24 | `v163-structread` | `6afbca8c6bd0f9be37b0b4de` | Pass 49.559 µs | WA 0.0625 | 16.033 µs | 无门禁记录 | 结构读通道（11:55 炮）（NOTES §1 标题） | — |
| 19 | 2026-11-17 11:39:13 | `v164-ecalib` | `6afbcc616bd0f9be37b438cc` | Pass 68.608 µs | WA 0 | 15.400 µs | 无门禁记录 | E 标定炮（用已知常量当刻度）（NOTES §1 标题） | — |
| 20 | 2026-11-17 11:50:41 | `v165-fraccode` | `6afbcf116bd0f9be37b8f100` | Pass 56.964 µs | WA 0.025 | 14.357 µs | 无门禁记录 | 分数编码炮（读数与 E 无关）（NOTES §1 标题） | — |
| 21 | 2026-11-17 11:53:55 | `v166-oneflip` | `6afbcfd36bd0f9be37ba3408` | Pass 54.781 µs | WA 0.4875 | 16.087 µs | 无门禁记录 | 通道底座诊断炮（只翻一个槽）（NOTES §1 标题） | — |
| 22 | 2026-11-17 11:57:07 | `v167-code3` | `6afbd0936bd0f9be37bb897c` | Pass 55.293 µs | WA 0.275 | 12.777 µs | 无门禁记录 | 3 位分数码（对 E 自适应）（NOTES §1 标题） | — |
| 23 | 2026-11-17 12:01:32 | `v168-lastxwin` | `6afbd19c6bd0f9be37bd5e29` | Pass 38.387 µs | WA 0.64375 | 10.803 µs | 无门禁记录 | 修 `b >= bx` 的空窗（整段查询白丢）（NOTES §1 标题） | — |
| 24 | 2026-11-17 12:04:42 | `v169-fullscan` | `6afbd25a6bd0f9be37bea969` | Pass 49.904 µs | WA 0.50625 | 10.677 µs | suffix-attrlocal-global-scan | 干净的全量扫描格（`seg` 强制关掉）（NOTES §1 标题） | NOTES `## 5. 提交读数（三要素）` 三项与台账逐字一致：`Pass 49.904 µs` / `0.50625` / `10.677 µs` |
| 25 | 2026-11-17 12:37:11 | `v171-gattr` | `6afbd9f76bd0f9be37cb27c1` | Pass 45.925 µs | WA 0.6375 | 11.227 µs | suffix-attr-global-scan | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 26 | 2026-11-17 12:40:27 | `v170-hostwin` | `6afbdabb6bd0f9be37cc7a25` | Pass 41.717 µs | WA 0.525 | 11.873 µs | suffix-attrlocal-global-scan | host 代算窗（等价优先）（NOTES §1 标题） | — |
| 27 | 2026-11-17 12:49:41 | `v115` | `6afbdce56bd0f9be37d02210` | Pass 44.165 µs | WA 0.5875 | 9.937 µs | suffix-attrlocal-global-scan | 同本表第 8 行（同一包 `v115-suffixlocal` 的第二次发射） | 台账变体名写 `v115`；对应目录为 `ops/radius/v115-suffixlocal`（仓内无 `ops/radius/v115`） |
| 28 | 2026-11-17 13:28:01 | `v170-hostwin` | `6afbe5e16bd0f9be37df0892` | Compile Error | - | - | suffix-attrlocal-global-scan | 同本表第 26 行（同一包 `v170-hostwin` 的第二次发射） | 同一包 `v170-hostwin` 的第二次发射，`op_kernel/radius.cpp` md5 与第 26 行相同 |
| 29 | 2026-11-17 13:31:23 | `v175-spinprobe` | `6afbe6ab6bd0f9be37e06bf1` | Pass 47.460 µs | WA 0.3875 | 15.383 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 30 | 2026-11-17 13:39:53 | `v177-nullkernel` | `6afbe8a96bd0f9be37e3ed3a` | WA 0.000625 13.283 µs | - | - | 无门禁记录 | 空核探针（只量地板，**不是交付物**）（NOTES §1 标题） | — |
| 31 | 2026-11-17 13:44:54 | `v173-closedattrg` | `6afbe9d66bd0f9be37e61995` | WA 0.95854 39.510 µs | - | - | closed-attr-global-scan | **闭合批窗 + 全局号剔除**（题面字面语义）（NOTES §1 标题） | — |
| 32 | 2026-11-17 14:07:35 | `v180-allempty` | `6afbef276bd0f9be37efaba8` | WA 0.87875 16.773 µs | - | - | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 33 | 2026-11-17 14:16:02 | `v182-pyslice` | `6afbf1226bd0f9be37f3681d` | Pass 44.361 µs | WA 0.3375 | 10.623 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 34 | 2026-11-17 14:19:15 | `v183-fullwinlocal` | `6afbf1e36bd0f9be37f4c5bc` | Pass 44.778 µs | WA 0.55625 | 9.857 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 35 | 2026-11-17 14:23:01 | `v184-orphanempty` | `6afbf2c56bd0f9be37f66c3a` | Pass 48.645 µs | WA 0.35625 | 12.970 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 36 | 2026-11-17 14:26:11 | `v185-naivefull` | `6afbf3836bd0f9be37f7e3dd` | Pass 53.341 µs | WA 0.5125 | 10.467 µs | 无门禁记录 | 未记载（该包 NOTES.md 的 §1 标题写的是 `v169-fullscan`，与 `v191-localj` 的 NOTES.md 逐字节相同（MD5 `5CE85731`）） | — |
| 37 | 2026-11-17 14:29:31 | `v186-fillrate` | `6afbf44b6bd0f9be37f95f8c` | Pass 37.128 µs | WA 0.00625 | 10.230 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 38 | 2026-11-17 14:32:52 | `v187-splitb0` | `6afbf5146bd0f9be37fae9e0` | Pass 38.747 µs | WA 0.15 | 10.770 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 39 | 2026-11-17 14:36:36 | `v188-pystart` | `6afbf5f46bd0f9be37fc91de` | WA 0.95771 43.231 µs | - | - | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 40 | 2026-11-17 14:40:31 | `v189-suffixnoign` | `6afbf6df6bd0f9be37fe5ae0` | Pass 47.412 µs | WA 0.6125 | 10.340 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 41 | 2026-11-17 14:44:04 | `v190-pynorm` | `6afbf7b46bd0f9be37000fdf` | Pass 38.798 µs | WA 0.56875 | 10.803 µs | 无门禁记录 | 未记载（该包 NOTES.md 与 `v115-suffixlocal` 逐字节相同，MD5 `37D1C6CF`） | — |
| 42 | 2026-11-17 15:31:33 | `v191-localj` | `6afc02d56bd0f9be371560a8` | Pass 49.688 µs | WA 0.45 | 15.810 µs | suffix-attrlocal-local-scan | 未记载（该包 NOTES.md 的 §1 标题写的是 `v169-fullscan`，与 `v185-naivefull` 的 NOTES.md 逐字节相同（MD5 `5CE85731`）） | — |
| 43 | 2026-11-18 00:00:25 | `v215-bxby` | `6afc7a196bd0f9be37f6cd08` | WA 0.013542 12.797 µs | - | - | suffix-attrlocal-global-scan | **仪器炮**：一发直接把用例 1 的 `bx` 与 `by` 读出来（NOTES §1 标题） | §5 只到 `### 5.4 实测成绩`；该处记 `precision = 0.013541666666666674`（与台账 `0.013542` **数值相同**、字面不同） |
| 44 | 2026-11-18 00:31:32 | `v202-faithful` | `6afc81646bd0f9be370449ac` | Pass 52.120 µs | WA 0.16875 | 15.963 µs | closed-attr-global-scan | 按题面原文做，不再猜 golden 的怪癖（NOTES §1 标题） | NOTES §5 正文为「（待发；发后在此补…）」，读数是后来写在 §6；§6 记 `prec = 0.16874999999999996`（与台账 `0.16875` **数值相同**、字面不同） |
| 45 | 2026-11-18 01:01:33 | `v195-nearestk` | `6afc886d6bd0f9be371079cb` | Pass 43.028 µs | WA 0.325 | 11.500 µs | 无格命中：S6 报「没有任何一格逐元素全等」 | 只换「选哪 K 个」这一个变量（NOTES §1 标题） | — |
| 46 | 2026-11-18 01:31:34 | `v198-localj` | `6afc8f766bd0f9be371bd3da` | Pass 40.431 µs | WA 0.2875 | 10.990 µs | suffix-attrlocal-local-scan | row1 改成**批内局部号**（`v115` 的单表达式改动）（NOTES §1 标题） | NOTES §5 表格是**未渲染的模板**（`sid = %s`、用例 1 `%s µs`、`precision = %s`、`%d/160`）⇒ 无数字可与台账比对 |
| 47 | 2026-11-18 02:02:21 | `v218-wrapscan` | `6afc96ad6bd0f9be3726a698` | Pass 35.653 µs | WA 0.7125 | 11.507 µs | wrap-attrlocal-global-scan | 环绕扫描（wrap-around scan）（NOTES §1 标题） | NOTES §5 表格同为未渲染占位符（`sid = %s`、用例 1/2 均为 `%s`）；数字 `0.7125` 只出现在 §5.1 正文 |
| 48 | 2026-11-18 02:32:32 | `v219-wraplocal` | `6afc9dc06bd0f9be37313a56` | Pass 46.740 µs | WA 0.325 | 17.513 µs | wrap-attrlocal-local-scan | 环绕扫描 × row1 批内局部号（NOTES §1 标题） | — |
| 49 | 2026-11-18 03:02:42 | `v221-wrapsorted` | `6afca4d26bd0f9be373bfe99` | Pass 49.902 µs | WA 0.3625 | 19.090 µs | wrap-attrlocal-global-scanidx | 04 Radius：环绕扫描 + **输出前按 j 升序**（S4）（NOTES §1 标题） | — |
| 50 | 2026-11-18 03:32:47 | `v203-equalbatch` | `6afcabdf6bd0f9be3745edcf` | Pass 57.002 µs | WA 0.21875 | 15.460 µs | 无格命中：S6 FAIL，最近格 `closed-attr-global-scan`，差 3 元素 | **唯一变量**：查询 → 批号 从 `searchsorted(ptr_y)` 改成均分（NOTES §1 标题） | NOTES §5 写「门禁 `S6` 精确命中该格」，而同文件 §2.1 写 `[7] S6: FAIL(最近=closed-attr-global-scan, 距离=3 元素)` ⇒ **NOTES 内部冲突**，表 2 按 §2.1 与门禁原文记 |
| 51 | 2026-11-18 04:02:47 | `v222-wrapdistidx` | `6afcb2e76bd0f9be374f7016` | Pass 61.048 µs | WA 0.21875 | 26.747 µs | wrap-attrlocal-global-distidx | 环绕池 + **最近 K**（distidx），单变量：只换「选哪 K 个」（NOTES §1 标题） | — |
| 52 | 2026-11-18 04:32:48 | `v226-pxbatch` | `6afcb9f06bd0f9be375813e7` | Pass 38.810 µs | WA 0.40625 | 11.053 µs | wrap-pxbatch-global-scan | 环绕池 + **落批指针改用 `ptr_x`**，单变量：只换「查询 `i` 落在哪个 x 批」（NOTES §1 标题） | — |
| 53 | 2026-11-18 05:02:48 | `v229-pystart` | `6afcc0f86bd0f9be376090bb` | Pass 45.480 µs | WA 0.4125 | 16.897 µs | wrap-pystart-global-scan | 环绕扫描，起点改成 `ptr_y[b]`（NOTES §1 标题） | — |
| 54 | 2026-11-18 05:32:50 | `v224-wrapequal` | `6afcc8026bd0f9be37694f14` | Pass 54.901 µs | WA 0.29375 | 14.190 µs | wrap-equalbatch-global-scan | 环绕扫描 × 等分批映射 × 全局剔除（NOTES §1 标题） | — |

## 表 2　54 炮的语义格（S6）

| # | 变体 | 语义格（S6 报的名字） | 出处 |
|---|---|---|---|
| 1 | `v111-xbatch-skip` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 2 | `v114-suffixskip` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 3 | `v116-suffixlocalj` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 4 | `v118-ringsweep` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 5 | `v120-yframej` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 6 | `v128-capfill` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 7 | `v117b-vec-suffix` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 8 | `v115-suffixlocal` | suffix-attrlocal-global-scan | `build/cellrank/baseline_v115.txt:5`、`build/cpuhost/v115_pre_submit_control.txt:6` |
| 9 | `v133-vecsync` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 10 | `v135-fillprobe10` | 无门禁记录 | `build/upd_ledger8.py:15` 记「故意不实现语义，**只做诊断**」 |
| 11 | `v125-closedglobal` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 12 | `v142-bygatedfull` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 13 | `v148-pyslice` | 无门禁记录 | 现存 `build/v148_gate*.log` 为 GBK 编码（`read` 工具判为 binary），未解码 |
| 14 | `v150-fp16arith` | 无门禁记录 | 现存 `build/v150_gate*.log` 为 GBK 编码（`read` 工具判为 binary），未解码 |
| 15 | `v151-closedby` | 无门禁记录 | 现存 `build/v151_gate*.log` 为 GBK 编码（`read` 工具判为 binary），未解码 |
| 16 | `v134-closedlocal` | 无门禁记录 | 现存 `build/v134_gate*.log` 为 GBK 编码（`read` 工具判为 binary），未解码 |
| 17 | `v153-batch-prefilter` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 18 | `v163-structread` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 19 | `v164-ecalib` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 20 | `v165-fraccode` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 21 | `v166-oneflip` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 22 | `v167-code3` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 23 | `v168-lastxwin` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 24 | `v169-fullscan` | suffix-attrlocal-global-scan | `build/_cd_v169-fullscan.u8.txt:54`、`build/shapemeter/_cell_after_v169-fullscan.txt:67` |
| 25 | `v171-gattr` | suffix-attr-global-scan | `build/pre_v171.txt:5` |
| 26 | `v170-hostwin` | suffix-attrlocal-global-scan | `build/pre_v170b.txt:5`、`ops/radius/v170-hostwin/NOTES.md:92` |
| 27 | `v115` | suffix-attrlocal-global-scan | 同第 8 行（同一包 `v115-suffixlocal`） |
| 28 | `v170-hostwin` | suffix-attrlocal-global-scan | 同第 26 行（同一包 `v170-hostwin`） |
| 29 | `v175-spinprobe` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 30 | `v177-nullkernel` | 无门禁记录 | `ops/radius/v177-nullkernel/NOTES.md:49` 记「`S6` 语义比对照样会失败，因为 kernel 已经不实现任何语义」 |
| 31 | `v173-closedattrg` | closed-attr-global-scan | `build/cellrank/pre_submit_v173.txt:6`、`ops/radius/v173-closedattrg/NOTES.md:42` |
| 32 | `v180-allempty` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 33 | `v182-pyslice` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 34 | `v183-fullwinlocal` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 35 | `v184-orphanempty` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 36 | `v185-naivefull` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 37 | `v186-fillrate` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 38 | `v187-splitb0` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 39 | `v188-pystart` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 40 | `v189-suffixnoign` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 41 | `v190-pynorm` | 无门禁记录 | 仓内未找到该包的 `[S6] 实现语义` 记录 |
| 42 | `v191-localj` | suffix-attrlocal-local-scan | `build/_v191_matrix_cellreg.txt:53` |
| 43 | `v215-bxby` | suffix-attrlocal-global-scan | `ops/radius/v215-bxby/NOTES.md`（门禁记录行 `OK   [S6] 实现语义 = ...`） |
| 44 | `v202-faithful` | closed-attr-global-scan | `build/overnight/FIRE_1118.md:124`、`build/shapemeter/_cell_before_ar_v202-faithful.txt:55`、`ops/radius/v202-faithful/NOTES.md:44` |
| 45 | `v195-nearestk` | 无格命中：S6 报「没有任何一格逐元素全等」 | `ops/radius/v195-nearestk/NOTES.md:56`；同文件还记 `by>1` 分支 ≡ `suffix-attrlocal-global-dist` |
| 46 | `v198-localj` | suffix-attrlocal-local-scan | `ops/radius/v198-localj/NOTES.md:75`、`build/shapemeter/_gate_v198.u8.txt:5` |
| 47 | `v218-wrapscan` | wrap-attrlocal-global-scan | `build/gate_v218_base.log:5`、`build/overnight/FIRE_1118.md:856`；同包 `NOTES.md` §4 另记门禁 `S6` FAIL（当时矩阵无 wrap 格） |
| 48 | `v219-wraplocal` | wrap-attrlocal-local-scan | `ops/radius/v219-wraplocal/NOTES.md`（`OK   [S6] 实现语义 = ...`）、`build/overnight/FIRE_1118.md:908` |
| 49 | `v221-wrapsorted` | wrap-attrlocal-global-scanidx | `ops/radius/v221-wrapsorted/NOTES.md`（`OK   [S6] 实现语义 = ...`） |
| 50 | `v203-equalbatch` | 无格命中：S6 FAIL，最近格 `closed-attr-global-scan`，差 3 元素 | `ops/radius/v203-equalbatch/NOTES.md:53` |
| 51 | `v222-wrapdistidx` | wrap-attrlocal-global-distidx | `ops/radius/v222-wrapdistidx/NOTES.md`、`build/_v222_gate_pre.txt:5` |
| 52 | `v226-pxbatch` | wrap-pxbatch-global-scan | `ops/radius/v226-pxbatch/NOTES.md`、`build/_v226_gate_rerun.stdout.txt:17` |
| 53 | `v229-pystart` | wrap-pystart-global-scan | `ops/radius/v229-pystart/NOTES.md`（`OK   [S6] 实现语义 = ...`） |
| 54 | `v224-wrapequal` | wrap-equalbatch-global-scan | `ops/radius/v224-wrapequal/NOTES.md`（`OK   [S6] 实现语义 = ...`） |

## 表 3　包完整性（52 个包，按 54 炮逐行列出）

| # | 变体（台账原文） | 目录 | `op_kernel/radius.cpp` md5（前 8） | 字节 | 有 §5 | 备注 |
|---|---|---|---|---|---|---|
| 1 | `v111-xbatch-skip` | `ops/radius/v111-xbatch-skip` | `61161754` | 14482 | 无 | — |
| 2 | `v114-suffixskip` | `ops/radius/v114-suffixskip` | `CFC9AC59` | 14108 | 无 | — |
| 3 | `v116-suffixlocalj` | `ops/radius/v116-suffixlocalj` | `2CFD619E` | 14184 | 无 | — |
| 4 | `v118-ringsweep` | `ops/radius/v118-ringsweep` | `ECE0E5D2` | 14430 | 无 | — |
| 5 | `v120-yframej` | `ops/radius/v120-yframej` | `5AE493D8` | 14247 | 无 | — |
| 6 | `v128-capfill` | `ops/radius/v128-capfill` | `5C74247C` | 14341 | 无 | — |
| 7 | `v117b-vec-suffix` | `ops/radius/v117b-vec-suffix` | `7E45D303` | 24690 | 无 | — |
| 8 | `v115-suffixlocal` | `ops/radius/v115-suffixlocal` | `3D62A584` | 14117 | 无 | — |
| 9 | `v133-vecsync` | `ops/radius/v133-vecsync` | `0DB69CB4` | 25106 | 无 | — |
| 10 | `v135-fillprobe10` | `ops/radius/v135-fillprobe10` | `3E71FD02` | 12177 | 无 | — |
| 11 | `v125-closedglobal` | `ops/radius/v125-closedglobal` | `E8ADF2C4` | 13519 | 无 | — |
| 12 | `v142-bygatedfull` | `ops/radius/v142-bygatedfull` | `E0FBA474` | 14454 | 无 | — |
| 13 | `v148-pyslice` | `ops/radius/v148-pyslice` | `9D743716` | 13874 | 无 | NOTES.md 与 `v125-closedglobal` 逐字节相同（MD5 `321AFEFC`） |
| 14 | `v150-fp16arith` | `ops/radius/v150-fp16arith` | `9BE629C4` | 15961 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 15 | `v151-closedby` | `ops/radius/v151-closedby` | `640751B0` | 13586 | 无 | NOTES.md 与 `v125-closedglobal` 逐字节相同（MD5 `321AFEFC`） |
| 16 | `v134-closedlocal` | `ops/radius/v134-closedlocal` | `2E44BA6D` | 13589 | 无 | — |
| 17 | `v153-batch-prefilter` | `ops/radius/v153-batch-prefilter` | `202B85C1` | 10626 | 无 | — |
| 18 | `v163-structread` | `ops/radius/v163-structread` | `0259DDA2` | 16203 | 有 | §5 = `## 5. 风险登记`，不是读数 |
| 19 | `v164-ecalib` | `ops/radius/v164-ecalib` | `A360146E` | 15375 | 有 | §5 = `## 5. 风险登记`，不是读数 |
| 20 | `v165-fraccode` | `ops/radius/v165-fraccode` | `8D1904DF` | 16288 | 有 | §5 = `## 5. 风险登记`，不是读数 |
| 21 | `v166-oneflip` | `ops/radius/v166-oneflip` | `2116F11C` | 15612 | 无 | — |
| 22 | `v167-code3` | `ops/radius/v167-code3` | `4B8D1137` | 15859 | 无 | — |
| 23 | `v168-lastxwin` | `ops/radius/v168-lastxwin` | `0184B5F1` | 14564 | 无 | — |
| 24 | `v169-fullscan` | `ops/radius/v169-fullscan` | `6ED5A1F5` | 14581 | 有 | §5 = `## 5. 提交读数（三要素）`，含读数 |
| 25 | `v171-gattr` | `ops/radius/v171-gattr` | `A9F184F1` | 14047 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 26 | `v170-hostwin` | `ops/radius/v170-hostwin` | `5D861EB5` | 19020 | 无 | — |
| 27 | `v115` | `ops/radius/v115-suffixlocal` | `3D62A584` | 14117 | 无 | 台账变体名 `v115`，目录按 `v115-suffixlocal` 记（仓内无 `ops/radius/v115`） |
| 28 | `v170-hostwin` | `ops/radius/v170-hostwin` | `5D861EB5` | 19020 | 无 | 与第 26 行同一包（第二次发射） |
| 29 | `v175-spinprobe` | `ops/radius/v175-spinprobe` | `3D62A584` | 14117 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`）；kernel md5 与 `v115-suffixlocal` 相同（同一份 kernel） |
| 30 | `v177-nullkernel` | `ops/radius/v177-nullkernel` | `BE8F3931` | 15550 | 无 | — |
| 31 | `v173-closedattrg` | `ops/radius/v173-closedattrg` | `E2E32D07` | 15207 | 无 | — |
| 32 | `v180-allempty` | `ops/radius/v180-allempty` | `3D62A584` | 14117 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`）；kernel md5 与 `v115-suffixlocal` 相同（同一份 kernel） |
| 33 | `v182-pyslice` | `ops/radius/v182-pyslice` | `AE590519` | 14182 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 34 | `v183-fullwinlocal` | `ops/radius/v183-fullwinlocal` | `49189783` | 14250 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 35 | `v184-orphanempty` | `ops/radius/v184-orphanempty` | `8578054C` | 14418 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 36 | `v185-naivefull` | `ops/radius/v185-naivefull` | `182EF941` | 14861 | 无 | NOTES.md 与 `v191-localj` 逐字节相同（MD5 `5CE85731`） |
| 37 | `v186-fillrate` | `ops/radius/v186-fillrate` | `D0DF2C25` | 14560 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 38 | `v187-splitb0` | `ops/radius/v187-splitb0` | `30072D19` | 14617 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 39 | `v188-pystart` | `ops/radius/v188-pystart` | `964321BE` | 14339 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 40 | `v189-suffixnoign` | `ops/radius/v189-suffixnoign` | `EB83DE53` | 14129 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 41 | `v190-pynorm` | `ops/radius/v190-pynorm` | `901D0FE3` | 14498 | 无 | NOTES.md 与 `v115-suffixlocal` 逐字节相同（MD5 `37D1C6CF`） |
| 42 | `v191-localj` | `ops/radius/v191-localj` | `606BCF30` | 14833 | 无 | NOTES.md 与 `v185-naivefull` 逐字节相同（MD5 `5CE85731`） |
| 43 | `v215-bxby` | `ops/radius/v215-bxby` | `55FE11DC` | 16313 | 有 | §5 = `## §5 三条本地验证` + `### 5.4 实测成绩`，含读数 |
| 44 | `v202-faithful` | `ops/radius/v202-faithful` | `747C4F98` | 14809 | 有 | §5 = `## 5. 提交记录`，正文「待发」；读数是写在 §6 |
| 45 | `v195-nearestk` | `ops/radius/v195-nearestk` | `C756F4CA` | 16992 | 无 | — |
| 46 | `v198-localj` | `ops/radius/v198-localj` | `D5401B21` | 14280 | 有 | §5 = `## 5. 实测读数`，表格是未渲染模板 |
| 47 | `v218-wrapscan` | `ops/radius/v218-wrapscan` | `B2B1D4F8` | 15040 | 有 | §5 = `## 5. 提交读数`，表格未渲染；数字在 §5.1 正文 |
| 48 | `v219-wraplocal` | `ops/radius/v219-wraplocal` | `EAD87B6F` | 15200 | 有 | §5 = `## 5. 提交读数（三要素）`，含读数 |
| 49 | `v221-wrapsorted` | `ops/radius/v221-wrapsorted` | `E973AC79` | 15613 | 有 | §5 = `## 5. 提交读数（三要素）`，含读数 |
| 50 | `v203-equalbatch` | `ops/radius/v203-equalbatch` | `152E64C4` | 15099 | 有 | §5 = `## 5. 提交记录`，含读数 |
| 51 | `v222-wrapdistidx` | `ops/radius/v222-wrapdistidx` | `46AE6B60` | 19001 | 有 | §5 = `## §5 提交读数（三要素…）`，含读数 |
| 52 | `v226-pxbatch` | `ops/radius/v226-pxbatch` | `EE7D1329` | 16011 | 有 | §5 = `## §5 提交读数`，含读数 |
| 53 | `v229-pystart` | `ops/radius/v229-pystart` | `B3C0B15B` | 15334 | 有 | §5 = `## §5 提交读数`，含读数 |
| 54 | `v224-wrapequal` | `ops/radius/v224-wrapequal` | `6FFB7F84` | 16899 | 有 | §5 = `## §5 提交读数`，含读数 |

## 4　计数与对账

- `build/shotlog.tsv` 表头 1 行 + 数据 **54** 行；本表表 1 行数 **54**。
- 54 炮落在 **52 个包目录**上（`v170-hostwin` 发射 2 次；台账第 8 行 `v115-suffixlocal` 与第 27 行 `v115` 是同一包）。
- 有 `NOTES.md` §5 的包：**15 个**（v163、v164、v165、v169、v198、v202-faithful、v203、v215-bxby、v218-wrapscan、v219-wraplocal、v221-wrapsorted、v222-wrapdistidx、v224-wrapequal、v226-pxbatch、v229-pystart）。
- 缺 §5 的包：**37 个**（其余全部）。
- 有 S6 语义格记录（含"无格命中"）的包：**18 个**；缺门禁记录的包：**34 个**。
- 台账 vs NOTES 读数的**数值**不一致：**0 处**。
- 台账 vs NOTES 读数的**字面/渲染**差异：**4 处** ——
  - `v202-faithful`：台账 `0.16875`；NOTES §6 记 `0.16874999999999996`（数值相同）。
  - `v215-bxby`：台账 `0.013542`；NOTES §5.4 记 `0.013541666666666674`（数值相同）。
  - `v198-localj`：NOTES §5 表格是未渲染的模板占位符（`%s` / `%d`），无可比数字。
  - `v218-wrapscan`：NOTES §5 表格是未渲染占位符（`%s`），数字只在 §5.1 正文。
- 另记三条与读数无关的观测（都是文件级事实，不做推断）：
  1. `NOTES.md` 逐字节相同的分组：**13 个文件**同为 MD5 `37D1C6CF`（`v115-suffixlocal` 本身 + 12 份拷贝：v150、v171、v175、v180、v182、v183、v184、v186、v187、v188、v189、v190）；**3 个文件**同为 `321AFEFC`（`v125-closedglobal` + v148、v151）；**2 个文件**同为 `5CE85731`（`v185-naivefull`、`v191-localj`，其 §1 标题写的是 `v169-fullscan`，而 `v169` 自己的 NOTES.md MD5 是 `872EC5BE`）⇒ 这些包的 §1 标题写的是**别的包**的名字，表 1"唯一变量"列因此记 `未记载`。
  2. `v115-suffixlocal` / `v175-spinprobe` / `v180-allempty` 三个包的 `op_kernel/radius.cpp` **md5 相同**（3D62A584，14117 B，即同一份 kernel 字节）。
  3. 表 3 的 md5 一律只取前 8 位，字节数取 `(Get-Item).Length`；**没有读取 kernel 正文**（纪律 §8.1）。
- 应用内冲突（照原文并列，不裁决）：`v203-equalbatch` 的 NOTES §5 写「门禁 `S6` 精确命中该格」，同文件 §2.1 写 `S6: FAIL(最近=closed-attr-global-scan, 距离=3 元素)`。

shotlog 数据行数 = 54，本表行数 = 54

## 补记记录

> 2026-11-18 05:47 给「表 3 记 `无`」的 37 个包，在各自 `ops/radius/<包>/NOTES.md` **末尾追加**了 `## §5 提交读数（补记 2026-11-18 05:47）` 小节；
> 只追加：每个文件写回前都断言过"新内容以原内容为前缀"，原有字节 **0 B** 被改动。
> 「原文件原有 CRLF 数」是追加**前**该文件里 `b'\r\n'` 的个数；追加后不变（新增字节里 0 个 CRLF，全部 LF）。
> 这些文件里的 CRLF 是**原来就有的**（`v125-closedglobal`、`v148-pyslice`、`v151-closedby`），未做换行归一——那会改动原有字节。

| # | 包 | 炮数 | 追加前字节 | 追加后字节 | 追加后文件里 `## §5` 个数 | 原文件原有 CRLF 数 |
|---|---|---|---|---|---|---|
| 1 | `v111-xbatch-skip` | 1 | 3790 | 4251 | 1 | 0 |
| 2 | `v114-suffixskip` | 1 | 4429 | 4891 | 1 | 0 |
| 3 | `v116-suffixlocalj` | 1 | 3350 | 3812 | 1 | 0 |
| 4 | `v118-ringsweep` | 1 | 2777 | 3238 | 1 | 0 |
| 5 | `v120-yframej` | 1 | 2663 | 3125 | 1 | 0 |
| 6 | `v128-capfill` | 1 | 3503 | 3965 | 1 | 0 |
| 7 | `v117b-vec-suffix` | 1 | 3313 | 3774 | 1 | 0 |
| 8 | `v115-suffixlocal` | 2 | 2013 | 2819 | 1 | 0 |
| 9 | `v133-vecsync` | 1 | 6274 | 6735 | 1 | 0 |
| 10 | `v135-fillprobe10` | 1 | 4373 | 4834 | 1 | 0 |
| 11 | `v125-closedglobal` | 1 | 2071 | 2532 | 1 | 1 |
| 12 | `v142-bygatedfull` | 1 | 4407 | 4868 | 1 | 0 |
| 13 | `v148-pyslice` | 1 | 2071 | 2529 | 1 | 1 |
| 14 | `v150-fp16arith` | 1 | 2013 | 2471 | 1 | 0 |
| 15 | `v151-closedby` | 1 | 2071 | 2533 | 1 | 1 |
| 16 | `v134-closedlocal` | 1 | 4566 | 5027 | 1 | 0 |
| 17 | `v153-batch-prefilter` | 1 | 1614 | 2075 | 1 | 0 |
| 18 | `v166-oneflip` | 1 | 3565 | 4026 | 1 | 0 |
| 19 | `v167-code3` | 1 | 2762 | 3222 | 1 | 0 |
| 20 | `v168-lastxwin` | 1 | 2500 | 2962 | 1 | 0 |
| 21 | `v171-gattr` | 1 | 2013 | 2474 | 1 | 0 |
| 22 | `v170-hostwin` | 2 | 9219 | 10000 | 1 | 0 |
| 23 | `v175-spinprobe` | 1 | 2013 | 2474 | 1 | 0 |
| 24 | `v177-nullkernel` | 1 | 2469 | 2931 | 1 | 0 |
| 25 | `v173-closedattrg` | 1 | 2992 | 3453 | 1 | 0 |
| 26 | `v180-allempty` | 1 | 2013 | 2474 | 1 | 0 |
| 27 | `v182-pyslice` | 1 | 2013 | 2474 | 1 | 0 |
| 28 | `v183-fullwinlocal` | 1 | 2013 | 2474 | 1 | 0 |
| 29 | `v184-orphanempty` | 1 | 2013 | 2475 | 1 | 0 |
| 30 | `v185-naivefull` | 1 | 2907 | 3368 | 1 | 0 |
| 31 | `v186-fillrate` | 1 | 2013 | 2475 | 1 | 0 |
| 32 | `v187-splitb0` | 1 | 2013 | 2472 | 1 | 0 |
| 33 | `v188-pystart` | 1 | 2013 | 2474 | 1 | 0 |
| 34 | `v189-suffixnoign` | 1 | 2013 | 2474 | 1 | 0 |
| 35 | `v190-pynorm` | 1 | 2013 | 2475 | 1 | 0 |
| 36 | `v191-localj` | 1 | 2907 | 3366 | 1 | 0 |
| 37 | `v195-nearestk` | 1 | 5728 | 6188 | 1 | 0 |

- 补记包数 **37**，`NOTES.md` 文件 **37** 个（一包一文件；18 个"内容逐字节相同"的包各在各的目录，追加后不再相同），覆盖炮数 **39**。
- 追加字节合计 **+17720 B**；原有字节改动 **0 B**。
- 37 个文件的 `## §5` 计数全为 1；`v115-suffixlocal`、`v170-hostwin` 各发 2 炮，写在同 1 节的两张表里。
- 至此 54 炮都有本地读数落点：15 个包原有 §5，37 个包本次补记（其中 `v195-nearestk` 的读数原本只写在 `## 1.` 里）。
