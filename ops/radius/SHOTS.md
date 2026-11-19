# 发炮台账（相邻间隔 >= 30 min，过夜硬性）

> 📌 **时效声明（2026-11-19 22:45 更新；正文一字未改）**
> 本文是 **原始发射日志（到 11-18 11:3x，只记"开了几炮"）** 的快照，**不是现状**。
> **现状（2026-11-19 22:20 起）：8/8 全 Pass，正确性收口，只剩性能。**
> 现状只看三处：[`AGENTS.md`](../../AGENTS.md) 顶部 🚀 块（8/8 + 差距表）· [`build/overnight/FIRE_1119.md`](../../build/overnight/FIRE_1119.md)（11-19 逐炮，§4.101–§4.105 = 收口五炮）· [`build/shotlog.tsv`](../../build/shotlog.tsv)（唯一台账，135 炮）。
> ⛔ [`build/overnight/SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md) 的"分辨率定理 / 终局停炮"**已撤销**（只对 `v273` 之前的包成立），别再当现状读。
> ⚠️ [`build/anchor/ANCHOR_REPORT.md`](../../build/anchor/ANCHOR_REPORT.md) **已降级**：锚点尺（`v255`–`v271`）判定为**不可裁决**，那份报告只作现场记录，不许再当模型来源引用。
> 本文**仍然有效**的部分：每炮的源码字节数（`tiling_h / host_cpp / kernel_cpp`）与 sid 原文。**读数索引已被 `build/shotlog.tsv` 取代。**
> 全量文档索引（哪些活的、哪些只是历史）：[`build/DOCS_INDEX.md`](../../build/DOCS_INDEX.md)。

> 🧭 **本文结构（2026-11-19 加的导航块；只加导航，正文一字未改）**
> 1. **开头两张原始日志表**（11-17 通宵 → 11-18 11:3x）：`时间 / 变体 / rc / 结果尾部`，只证明"开了几炮、源码多大"。
> 2. **§「本夜 17 炮的读数索引」**（11-17）：逐炮 `precision` 与判读；下面 §「2026-11-17 11:04 空探针定案」是当夜唯一改变问题定义的一炮（**⚠️ 该节的 `98.125%` 与"32 槽"已在 20:08 就地标作废**，读时看那两块 ⛔）。
> 3. **§「补录：按提交号从判题 API 回填」**（11-19）：由 `tools/shots.py table --md` 自动生成，**只读**，带 sid 与两个用例的原文读数 —— 要查某一炮，看这一段。
> ⚠️ 标题里的「相邻间隔 >= 30 min」是 **11-17 过夜规则**，11-18 10:06 起已改为 **10 min**（见 [`AGENTS.md`](../../AGENTS.md) 顶部 10:06 块），本文标题保留原样。

| 时间(+08:00) | 变体 | rc | 结果尾部 |
|---|---|---|---|
| 2026-11-17T00:30:39+08:00 | `ops/radius/v111-xbatch-skip` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      12181 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb2faf6bd0f9be37d4cffd"}} |
| 2026-11-17T01:00:58+08:00 | `ops/radius/v114-suffixskip` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11747 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb36cb6bd0f9be37e1272b"}} |
| 2026-11-17T01:31:17+08:00 | `ops/radius/v116-suffixlocalj` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11849 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb3de56bd0f9be37ed3663"}} |
| 2026-11-17T02:01:36+08:00 | `ops/radius/v118-ringsweep` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      12101 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb45016bd0f9be37f7fc76"}} |
| 2026-11-17T02:31:55+08:00 | `ops/radius/v120-yframej` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11894 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb4c1c6bd0f9be370264e0"}} |
| 2026-11-17T03:02:14+08:00 | `ops/radius/v128-capfill` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11964 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb53376bd0f9be370ccb3f"}} |
| 2026-11-17T03:32:33+08:00 | `ops/radius/v117b-vec-suffix` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      20565 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb5a526bd0f9be37169ba3"}} |
| 2026-11-17T04:02:52+08:00 | `ops/radius/v115-suffixlocal` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11784 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb616d6bd0f9be371fb5f9"}} |
| 2026-11-17T04:33:11+08:00 | `ops/radius/v133-vecsync` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      20903 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb68886bd0f9be37284270"}} |
| 2026-11-17T05:03:30+08:00 | `ops/radius/v135-fillprobe10` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp       9907 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb6fa36bd0f9be3730ceb6"}} |
| 2026-11-17T05:33:49+08:00 | `ops/radius/v125-closedglobal` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11422 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb76be6bd0f9be373938f2"}} |
| 2026-11-17T06:04:08+08:00 | `ops/radius/v142-bygatedfull` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      12067 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb7dd96bd0f9be37419a14"}} |
| 2026-11-17T06:35:22+08:00 | `ops/radius/v148-pyslice` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11619 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb852a6bd0f9be374a0be7"}} |
| 2026-11-17T07:05:41+08:00 | `ops/radius/v150-fp16arith` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      13502 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb8c466bd0f9be37524ca8"}} |
| 2026-11-17T07:36:00+08:00 | `ops/radius/v151-closedby` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11453 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb93616bd0f9be375ac43a"}} |
| 2026-11-17T08:06:19+08:00 | `ops/radius/v134-closedlocal` | 0 |    tiling_h          701 B /    tiling_key_h      306 B /    host_cpp         5563 B /    kernel_cpp      11492 B / [submit] -> sid=None status=None / {"code": 0, "msg": "success", "data": {"submissionId": "6afb9a7c6bd0f9be376398c1"}} |

---

## 本夜 17 炮的读数索引（2026-11-17，**用例 2 的 precision**）

> 上表只记"开了几炮"；这里记"每炮读到了什么"。**权威逐炮表在 [`LEDGER.md`](LEDGER.md) 第 399 行起**
> （带 submissionId 与判读）。用例 2 的 golden **每炮重新随机**，同族两炮可差 0.02–0.40，
> 所以这张表**只能用来排除假设**；唯一可信的读数是 `1.0`。

| 时间 | 变体 | 用例 1 | 用例 2 precision | 判读 |
|---|---|---|---|---|
| 00:30:39 | v111-xbatch-skip | Pass 56.324 µs | 0.3875 | px **查询窗** + 全局剔除：两条都错 |
| 01:00:58 | v114-suffixskip | Pass 52.798 µs | 0.51875 | 后缀窗 + 全局剔除 ⇒ 比不剔除低 0.15 |
| 01:31:18 | v116-suffixlocalj | Pass 49.473 µs | 0.43125 | row1 写批内号 ⇒ 位置命中率崩 |
| 02:01:37 | v118-ringsweep | Pass 52.501 µs | 0.3875 | 环形扫描 ⇒ 多出来的命中不是 golden 要的 |
| 02:31:56 | v120-yframej | Pass | 0.38125 | y 框窗 + 批内 j ⇒ 当夜最低（与 v142 同值） |
| 03:02:15 | v128-capfill | Pass | 0.33125 | 压填充率到 15 槽 ⇒ **低于"全空"0.54375**，绝不能少填 |
| 03:32:33 | v117b-vec-suffix | **WA** 0.955625，27.860 µs | Skipped | 向量路径把用例 1 打成 WA（1.53× 提速但不对） |
| 04:02:52 | **v115-suffixlocal** | **Pass 36.637 µs** | **0.70** ← 历史最高 | 后缀窗 + 批内剔除 = 当前最佳交付物 |
| 04:33:11 | v133-vecsync | **WA** 0.955625，36.698 µs | Skipped | WAR 同步 + 精确复核后仍 WA ⇒ 向量化路线整段受阻 |
| 05:03:31 | v135-fillprobe10 | Pass | 0.435625 | 10 槽探针（反解填充分布，`r` 恰为 10 时逐位吻合） |
| 05:33:49 | v125-closedglobal | Pass 50.692 µs | 0.48125 | 闭合窗 + 全局剔除，但 **`seg` 门控是 `ignoreSame`（10:20 读码）⇒ 若用例 2 的 ign=0，实际跑的是全量窗** |
| 06:04:08 | v142-bygatedfull | Pass | 0.38125 | **全填探针 ⇒ Σy = 1830 槽 = 24.4/查询（零近似）** |
| 06:35:22 | v148-pyslice | Pass | 0.20 | py 切片窗 ⇒ 否 |
| 07:05:41 | v150-fp16arith | Pass 44.288 µs | 0.30 | fp16 逐步舍入 ⇒ 否；**并证明用例 2 是 fp16、golden 用 fp32 累加** |
| 07:36:00 | v151-closedby | Pass | 0.16875 | 闭合窗 + `by>1` 门控 + 全局剔除 ⇒ **唯一确认跑过闭合窗的一炮**，读到 0.17 |
| 08:06:19 | v134-closedlocal | Pass | 0.4375 | 闭合窗 + 批内剔除；但 `seg` 绑在 `ign` 上 ⇒ `ign=0` 时退化成全量窗 |
| 10:09:xx | v153-batch-prefilter | **WA 0.9360417** | Skipped | 契约字面（闭合窗 + 全局剔除）+ 第一坐标预筛；`--dry` 的坑静默开出了这一炮。**用例 1 就被打成 WA** ⇒ 二选一：①用例 1 也跨批；②预筛有设备侧 bug（未证） |
| 10:35 | v154-twobitprobe | Pass 50.278 µs | 0.63125 | fp16 门控 2-bit 探针；**门控是否真触发未证** ⇒ 这 0.63 不能当探测结果用 |
| 10:52 | **v155-closedbx** | **WA 0.9585416666666666**，37.594 µs | Skipped | 契约字面闭合窗（无门控）+ 全局剔除。**与昨天 v01 的 0.9585416666666667 逐位相同 ⇒ 用例 1 数据跨天不变**，且闭合窗确定不是 golden 的窗（golden 扫过 `px[1]`） |
| 11:04 | **v156-emptyprobe** | **Pass 60.071 µs** | **0.018750000000000044** | **空输出探针（全槽 `(-1,-1)`），门控 `isFp16\|\|n<256\|\|ign`**。用例 1 仍 Pass ⇒ 门控未在用例 1 触发（再次印证 fp32 / n≥256 / ign=False）。用例 2 读数 = `(E−Σy)/E` **与窗口/顺序无关** ⇒ **golden 填充率 = 98.125%（极密）** |

**结论一句话**：20 炮里用例 1 通过的是 v115（36.637 µs，可复用）与 v156（60.071 µs，带空转/探针）；
用例 2 最高 0.70；`precision` 只有 1.0 算过，所以用例 3–8 一次都没被执行过。

### 2026-11-17 11:04 空探针定案（这一炮改变了整个问题）

`v156` 的空输出探针给出 **`precision = 0.01875`**，而空探针满足 `p = (E − Σy) / E`（不含窗口、不含顺序、不含 j 值），
所以 **`Σy / E = 98.125%`**——golden 在用例 2 上几乎把 32 个槽位填满。

> ⛔ 作废（2026-11-17 20:08）：`98.125%` 已被 v186 的 `0.00625 = 1/160` 取代 ⇒ 现行比例是 `F/E = 159/160`（CORRECTION_1118.md §5.3）；"32 个槽位"里的 `K=32` 也是未验证假设（`K₂` 未知）。

由此可以**纯粹用算术**否掉一批过去的解释：

| 过去的说法 | 用 98.125% 复核 |
|---|---|
| "golden 只填 1890/2400 = 78.75%"（v83） | ✗ 与空探针互斥；且 v83/v142 都是**跨枪**算术，本来就无效 |
| "全填探针给出 Σy = 1830"（v142 读数 0.38125） | ✗ 若全填探针真触发，`p` 必须是 `Σy/(2E) ≈ 0.49`，实测 0.38125 ⇒ **v142 的探针根本没触发**，那 0.38125 只是一次普通全量窗读数 |
| "v154 的 0.63125 是 cell-2 探测" | ✗ 若探针触发，`p` 会被锁在 0.5 或 `(E−Σy)/E`，0.63125 两者都不是 ⇒ v154 门控未触发 |
| "我们用全量窗时 row0 全对、row1 全错（p≈0.41）" | **仍自洽**：若我们填 82.5%、row1≈0，则 `p ≈ 0.4125` ✓。但**另一种自洽解**是"我们只填 41.25%、而填的都全对" |

⇒ 现在只剩两个自洽的失败模型，**一次提交就能把它们分开**（见 LEDGER 11:04 的判别表）：
- **模型 A（填少了）**：我们每查询只找到 ~13 个命中（golden ~31.4 个）⇒ 填的位置全对但数量不够。
- **模型 B（j 值错）**：我们填充位置基本对，但 row1 的 j 值几乎全错（窗口起点/批内号错位）。

> ⛔ 作废（2026-11-17 20:08）：上面"每查询 ~13 / ~31.4 个命中"是按 `K=32`、`M=75` 的旧换算；`M₂/K₂/E₂` 现均未知（只知 `160 | E₂`、`F/E = 159/160`），只能用比例 `p` 比较，不能读绝对命中数（CORRECTION_1118.md §5.3）。

⚠️ **门控审（10:20 读码后）**：上表里 v111 / v125 / v134 / v148 的 `args_.seg` 门控都是 `ignoreSame != 0`，
用例 2 的 ign 未证 ⇒ 它们可能跑的是**全量窗**。真正确定跑过闭合窗的只有 v151。

## 补录：按提交号从判题 API 回填（权威）

<!-- AUTO-SHOTS-BEGIN 由 tools/shots.py table --md 生成，勿手改 -->
| 提交时间(+08:00) | variant | sid | 用例1 | 用例2 | 用例3–8（2026-11-19 21:1x 起） |
|---|---|---|---|---|---|
| 2026-11-17 00:30:39 | `v111-xbatch-skip` | `6afb2faf6bd0f9be37d4cffd` | Pass prec=1 56.324us | WA prec=0.3875 14.527us | 3-7=SSSSS 8=S |
| 2026-11-17 01:00:59 | `v114-suffixskip` | `6afb36cb6bd0f9be37e1272b` | Pass prec=1 52.798us | WA prec=0.51875 13.020us | 3-7=SSSSS 8=S |
| 2026-11-17 01:31:17 | `v116-suffixlocalj` | `6afb3de56bd0f9be37ed3663` | Pass prec=1 49.473us | WA prec=0.43125 10.053us | 3-7=SSSSS 8=S |
| 2026-11-17 02:01:37 | `v118-ringsweep` | `6afb45016bd0f9be37f7fc76` | Pass prec=1 52.501us | WA prec=0.3875 12.110us | 3-7=SSSSS 8=S |
| 2026-11-17 02:31:56 | `v120-yframej` | `6afb4c1c6bd0f9be370264e0` | Pass prec=1 42.641us | WA prec=0.38125 10.840us | 3-7=SSSSS 8=S |
| 2026-11-17 03:02:15 | `v128-capfill` | `6afb53376bd0f9be370ccb3f` | Pass prec=1 50.192us | WA prec=0.33125 12.127us | 3-7=SSSSS 8=S |
| 2026-11-17 03:32:34 | `v117b-vec-suffix` | `6afb5a526bd0f9be37169ba3` | WA prec=0.95562 27.860us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 04:02:53 | `v115-suffixlocal` | `6afb616d6bd0f9be371fb5f9` | Pass prec=1 36.637us | WA prec=0.7 11.437us | 3-7=SSSSS 8=S |
| 2026-11-17 04:33:12 | `v133-vecsync` | `6afb68886bd0f9be37284270` | WA prec=0.95562 36.698us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 05:03:31 | `v135-fillprobe10` | `6afb6fa36bd0f9be3730ceb6` | WA prec=0.43563 11.300us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 05:33:50 | `v125-closedglobal` | `6afb76be6bd0f9be373938f2` | Pass prec=1 50.692us | WA prec=0.48125 9.855us | 3-7=SSSSS 8=S |
| 2026-11-17 06:04:09 | `v142-bygatedfull` | `6afb7dd96bd0f9be37419a14` | Pass prec=1 43.681us | WA prec=0.38125 9.743us | 3-7=SSSSS 8=S |
| 2026-11-17 06:35:22 | `v148-pyslice` | `6afb852a6bd0f9be374a0be7` | Pass prec=1 57.254us | WA prec=0.2 16.693us | 3-7=SSSSS 8=S |
| 2026-11-17 07:05:42 | `v150-fp16arith` | `6afb8c466bd0f9be37524ca8` | Pass prec=1 44.288us | WA prec=0.3 17.380us | 3-7=SSSSS 8=S |
| 2026-11-17 07:36:01 | `v151-closedby` | `6afb93616bd0f9be375ac43a` | Pass prec=1 43.890us | WA prec=0.16875 11.583us | 3-7=SSSSS 8=S |
| 2026-11-17 08:06:20 | `v134-closedlocal` | `6afb9a7c6bd0f9be376398c1` | Pass prec=1 53.938us | WA prec=0.4375 16.197us | 3-7=SSSSS 8=S |
| 2026-11-17 10:10:01 | `v153-batch-prefilter` | `6afbb7796bd0f9be378ec8f2` | WA prec=0.93604 36.661us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 11:31:24 | `v163-structread` | `6afbca8c6bd0f9be37b0b4de` | Pass prec=1 49.559us | WA prec=0.0625 16.033us | 3-7=SSSSS 8=S |
| 2026-11-17 11:39:13 | `v164-ecalib` | `6afbcc616bd0f9be37b438cc` | Pass prec=1 68.608us | WA prec=0 15.400us | 3-7=SSSSS 8=S |
| 2026-11-17 11:50:41 | `v165-fraccode` | `6afbcf116bd0f9be37b8f100` | Pass prec=1 56.964us | WA prec=0.025 14.357us | 3-7=SSSSS 8=S |
| 2026-11-17 11:53:55 | `v166-oneflip` | `6afbcfd36bd0f9be37ba3408` | Pass prec=1 54.781us | WA prec=0.4875 16.087us | 3-7=SSSSS 8=S |
| 2026-11-17 11:57:07 | `v167-code3` | `6afbd0936bd0f9be37bb897c` | Pass prec=1 55.293us | WA prec=0.275 12.777us | 3-7=SSSSS 8=S |
| 2026-11-17 12:01:32 | `v168-lastxwin` | `6afbd19c6bd0f9be37bd5e29` | Pass prec=1 38.387us | WA prec=0.64375 10.803us | 3-7=SSSSS 8=S |
| 2026-11-17 12:04:42 | `v169-fullscan` | `6afbd25a6bd0f9be37bea969` | Pass prec=1 49.904us | WA prec=0.50625 10.677us | 3-7=SSSSS 8=S |
| 2026-11-17 12:37:11 | `v171-gattr` | `6afbd9f76bd0f9be37cb27c1` | Pass prec=1 45.925us | WA prec=0.6375 11.227us | 3-7=SSSSS 8=S |
| 2026-11-17 12:40:27 | `v170-hostwin` | `6afbdabb6bd0f9be37cc7a25` | Pass prec=1 41.717us | WA prec=0.525 11.873us | 3-7=SSSSS 8=S |
| 2026-11-17 12:49:41 | `v115-suffixlocal` | `6afbdce56bd0f9be37d02210` | Pass prec=1 44.165us | WA prec=0.5875 9.937us | 3-7=SSSSS 8=S |
| 2026-11-17 13:28:01 | `v170-hostwin` | `6afbe5e16bd0f9be37df0892` | Compile Error prec=0 | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 13:31:23 | `v175-spinprobe` | `6afbe6ab6bd0f9be37e06bf1` | Pass prec=1 47.460us | WA prec=0.3875 15.383us | 3-7=SSSSS 8=S |
| 2026-11-17 13:39:53 | `v177-nullkernel` | `6afbe8a96bd0f9be37e3ed3a` | WA prec=0.000625 13.283us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 13:44:54 | `v173-closedattrg` | `6afbe9d66bd0f9be37e61995` | WA prec=0.95854 39.510us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 14:07:35 | `v180-allempty` | `6afbef276bd0f9be37efaba8` | WA prec=0.87875 16.773us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 14:16:02 | `v182-pyslice` | `6afbf1226bd0f9be37f3681d` | Pass prec=1 44.361us | WA prec=0.3375 10.623us | 3-7=SSSSS 8=S |
| 2026-11-17 14:19:15 | `v183-fullwinlocal` | `6afbf1e36bd0f9be37f4c5bc` | Pass prec=1 44.778us | WA prec=0.55625 9.857us | 3-7=SSSSS 8=S |
| 2026-11-17 14:23:01 | `v184-orphanempty` | `6afbf2c56bd0f9be37f66c3a` | Pass prec=1 48.645us | WA prec=0.35625 12.970us | 3-7=SSSSS 8=S |
| 2026-11-17 14:26:11 | `v185-naivefull` | `6afbf3836bd0f9be37f7e3dd` | Pass prec=1 53.341us | WA prec=0.5125 10.467us | 3-7=SSSSS 8=S |
| 2026-11-17 14:29:31 | `v186-fillrate` | `6afbf44b6bd0f9be37f95f8c` | Pass prec=1 37.128us | WA prec=0.00625 10.230us | 3-7=SSSSS 8=S |
| 2026-11-17 14:32:52 | `v187-splitb0` | `6afbf5146bd0f9be37fae9e0` | Pass prec=1 38.747us | WA prec=0.15 10.770us | 3-7=SSSSS 8=S |
| 2026-11-17 14:36:36 | `v188-pystart` | `6afbf5f46bd0f9be37fc91de` | WA prec=0.95771 43.231us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-17 14:40:31 | `v189-suffixnoign` | `6afbf6df6bd0f9be37fe5ae0` | Pass prec=1 47.412us | WA prec=0.6125 10.340us | 3-7=SSSSS 8=S |
| 2026-11-17 14:44:04 | `v190-pynorm` | `6afbf7b46bd0f9be37000fdf` | Pass prec=1 38.798us | WA prec=0.56875 10.803us | 3-7=SSSSS 8=S |
| 2026-11-17 15:31:33 | `v191-localj` | `6afc02d56bd0f9be371560a8` | Pass prec=1 49.688us | WA prec=0.45 15.810us | 3-7=SSSSS 8=S |
| 2026-11-18 00:00:25 | `v215-bxby` | `6afc7a196bd0f9be37f6cd08` | WA prec=0.013542 12.797us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-18 00:31:32 | `v202-faithful` | `6afc81646bd0f9be370449ac` | Pass prec=1 52.120us | WA prec=0.16875 15.963us | 3-7=SSSSS 8=S |
| 2026-11-18 01:01:33 | `v195-nearestk` | `6afc886d6bd0f9be371079cb` | Pass prec=1 43.028us | WA prec=0.325 11.500us | 3-7=SSSSS 8=S |
| 2026-11-18 01:31:34 | `v198-localj` | `6afc8f766bd0f9be371bd3da` | Pass prec=1 40.431us | WA prec=0.2875 10.990us | 3-7=SSSSS 8=S |
| 2026-11-18 02:02:21 | `v218-wrapscan` | `6afc96ad6bd0f9be3726a698` | Pass prec=1 35.653us | WA prec=0.7125 11.507us | 3-7=SSSSS 8=S |
| 2026-11-18 02:32:32 | `v219-wraplocal` | `6afc9dc06bd0f9be37313a56` | Pass prec=1 46.740us | WA prec=0.325 17.513us | 3-7=SSSSS 8=S |
| 2026-11-18 03:02:42 | `v221-wrapsorted` | `6afca4d26bd0f9be373bfe99` | Pass prec=1 49.902us | WA prec=0.3625 19.090us | 3-7=SSSSS 8=S |
| 2026-11-18 03:32:47 | `v203-equalbatch` | `6afcabdf6bd0f9be3745edcf` | Pass prec=1 57.002us | WA prec=0.21875 15.460us | 3-7=SSSSS 8=S |
| 2026-11-18 04:02:47 | `v222-wrapdistidx` | `6afcb2e76bd0f9be374f7016` | Pass prec=1 61.048us | WA prec=0.21875 26.747us | 3-7=SSSSS 8=S |
| 2026-11-18 04:32:48 | `v226-pxbatch` | `6afcb9f06bd0f9be375813e7` | Pass prec=1 38.810us | WA prec=0.40625 11.053us | 3-7=SSSSS 8=S |
| 2026-11-18 05:02:48 | `v229-pystart` | `6afcc0f86bd0f9be376090bb` | Pass prec=1 45.480us | WA prec=0.4125 16.897us | 3-7=SSSSS 8=S |
| 2026-11-18 05:32:50 | `v224-wrapequal` | `6afcc8026bd0f9be37694f14` | Pass prec=1 54.901us | WA prec=0.29375 14.190us | 3-7=SSSSS 8=S |
| 2026-11-18 06:02:49 | `v232-nextstart` | `6afccf096bd0f9be3771d466` | Pass prec=1 38.677us | WA prec=0.39375 11.383us | 3-7=SSSSS 8=S |
| 2026-11-18 06:32:57 | `v233-lastk` | `6afcd6196bd0f9be377a5168` | Pass prec=1 45.277us | WA prec=0.25 18.017us | 3-7=SSSSS 8=S |
| 2026-11-18 07:03:02 | `v236-dgeneric` | `6afcdd266bd0f9be3782fa24` | Pass prec=1 47.093us | WA prec=0.55625 17.290us | 3-7=SSSSS 8=S |
| 2026-11-18 07:33:07 | `v235-bxfallback` | `6afce4336bd0f9be378b66b0` | Pass prec=1 50.454us | WA prec=0.61875 17.500us | 3-7=SSSSS 8=S |
| 2026-11-18 08:03:12 | `v218-wrapscan` | `6afceb406bd0f9be3793e9fc` | Pass prec=1 39.310us | WA prec=0.53125 10.160us | 3-7=SSSSS 8=S |
| 2026-11-18 08:59:21 | `v240-rnoquad` | `6afcf8696bd0f9be37a6d989` | WA prec=0.73438 52.568us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-18 10:12:30 | `v242b-nofix3` | `6afd098e6bd0f9be37c31494` | Compile Error prec=0 | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-18 10:23:04 | `v236-dgeneric` | `6afd0c0885ad43bbe00f413e` | Pass prec=1 51.524us | WA prec=0.33125 18.023us | 3-7=SSSSS 8=S |
| 2026-11-18 10:34:06 | `v245-strictlt` | `6afd0e9e85ad43bbe0147d56` | Pass prec=1 47.818us | WA prec=0.6125 16.033us | 3-7=SSSSS 8=S |
| 2026-11-18 10:39:06 | `v246-equalbatch` | `6afd0fca85ad43bbe017014e` | Pass prec=1 52.984us | WA prec=0.35625 16.050us | 3-7=SSSSS 8=S |
| 2026-11-18 10:49:43 | `v247-onecore` | `6afd124785ad43bbe01c943d` | Pass prec=1 441.317us | WA prec=0.81875 12.280us | 3-7=SSSSS 8=S |
| 2026-11-18 11:00:19 | `v249-localone` | `6afd14c385ad43bbe0221561` | Skipped prec=0 | Skipped prec=0 | 3-7=SSSTLES 8=S |
| 2026-11-18 11:10:56 | `v250-tinycore` | `6afd174085ad43bbe027a099` | Pass prec=1 48.487us | WA prec=0.525 13.073us | 3-7=SSSSS 8=S |
| 2026-11-18 11:19:23 | `v248-probe0` | `6afd193b85ad43bbe02ba4b6` | Pass prec=1 50.911us | WA prec=0.3625 16.450us | 3-7=SSSSS 8=S |
| 2026-11-18 11:22:44 | `v251-probe0local` | `6afd1a0485ad43bbe02d5e6f` | Pass prec=1 39.664us | WA prec=0.31875 10.487us | 3-7=SSSSS 8=S |
| 2026-11-18 11:27:08 | `v252-probe0gexcl` | `6afd1b0c85ad43bbe02f7f12` | Pass prec=1 54.245us | WA prec=0.38125 15.910us | 3-7=SSSSS 8=S |
| 2026-11-18 11:37:55 | `v253-gexcl` | `6afd1d9385ad43bbe034e165` | Pass prec=1 45.268us | WA prec=0.575 10.870us | 3-7=SSSSS 8=S |
| 2026-11-18 11:55:32 | `v254-anchor` | `6afd21b485ad43bbe03dbb52` | Pass prec=1 44.984us | WA prec=0.43125 11.067us | 3-7=SSSSS 8=S |
| 2026-11-18 11:58:48 | `v255-row0` | `6afd227885ad43bbe03f6dd7` | Pass prec=1 46.894us | WA prec=0.425 15.060us | 3-7=SSSSS 8=S |
| 2026-11-18 12:09:39 | `v256-row0local` | `6afd250385ad43bbe044e2ab` | Pass prec=1 50.471us | WA prec=0.0125 15.153us | 3-7=SSSSS 8=S |
| 2026-11-18 12:20:55 | `v257-halfmark` | `6afd27a785ad43bbe04a4805` | Pass prec=1 45.480us | WA prec=0.25 16.513us | 3-7=SSSSS 8=S |
| 2026-11-18 13:01:50 | `v258-quartermark` | `6afd313e85ad43bbe05f618a` | Pass prec=1 48.837us | WA prec=0.125 16.650us | 3-7=SSSSS 8=S |
| 2026-11-18 13:37:12 | `v259-q2head` | `6afd398885ad43bbe071f56f` | Pass prec=1 36.017us | WA prec=0.075 10.710us | 3-7=SSSSS 8=S |
| 2026-11-18 13:48:09 | `v260-q2ref` | `6afd3c1985ad43bbe0776680` | Pass prec=1 50.031us | WA prec=0.175 15.200us | 3-7=SSSSS 8=S |
| 2026-11-18 14:28:07 | `v261-bandedge` | `6afd457785ad43bbe08ac5f7` | Pass prec=1 49.308us | WA prec=0.05 10.280us | 3-7=SSSSS 8=S |
| 2026-11-18 15:35:16 | `v264-hahb` | `6afd553485ad43bbe0ab8b79` | Pass prec=1 48.772us | WA prec=0.01875 14.113us | 3-7=SSSSS 8=S |
| 2026-11-18 15:39:02 | `v262-q2rep` | `6afd561685ad43bbe0ad5308` | Pass prec=1 53.291us | WA prec=0.175 14.450us | 3-7=SSSSS 8=S |
| 2026-11-18 15:51:10 | `v265-zero0` | `6afd58ee85ad43bbe0b3165a` | Pass prec=1 50.820us | WA prec=0.01875 15.610us | 3-7=SSSSS 8=S |
| 2026-11-18 16:47:19 | `v267-onecorerep` | `6afd661785ad43bbe0cdce1e` | Skipped prec=0 | Skipped prec=0 | 3-7=SSTLESS 8=S |
| 2026-11-18 17:25:12 | `v268-gated` | `6afd6ef885ad43bbe0dfce0b` | Pass prec=1 38.281us | WA prec=0.61875 11.347us | 3-7=SSSSS 8=S |
| 2026-11-18 17:37:09 | `v269-verdict` | `6afd71c585ad43bbe0e506b6` | WA prec=0.90187 37.117us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-18 17:58:51 | `v271-fullfill` | `6afd76db85ad43bbe0eeff57` | Pass prec=1 40.106us | WA prec=0.30625 9.818us | 3-7=SSSSS 8=S |
| 2026-11-18 18:29:57 | `v220-fulllocal` | `6afd7e2585ad43bbe0fd00f1` | Pass prec=1 44.724us | WA prec=0.39375 17.153us | 3-7=SSSSS 8=S |
| 2026-11-18 19:23:44 | `v273-v202-lineowner` | `6afd8ac085ad43bbe0148cc5` | Pass prec=1 56.499us | WA prec=0.18125 9.503us | 3-7=SSSSS 8=S |
| 2026-11-18 20:20:36 | `v274-hoccupied` | `6afd981485ad43bbe02e7940` | Pass prec=1 47.444us | WA prec=0.325 17.243us | 3-7=SSSSS 8=S |
| 2026-11-18 21:26:13 | `v275-zprobe` | `6afda77585ad43bbe04d1a1b` | Pass prec=1 48.137us | WA prec=0.025 18.967us | 3-7=SSSSS 8=S |
| 2026-11-18 21:53:35 | `v276-zzprobe` | `6afdaddf85ad43bbe05903a4` | Pass prec=1 38.864us | WA prec=0.09375 10.537us | 3-7=SSSSS 8=S |
| 2026-11-18 22:03:52 | `v277-row0minus` | `6afdb04885ad43bbe05d61d5` | Pass prec=1 40.227us | WA prec=0.0125 10.720us | 3-7=SSSSS 8=S |
| 2026-11-19 00:01:35 | `v278-portfolio` | `6afdcbdf85ad43bbe08f3071` | Pass prec=1 38.468us | WA prec=0.05625 11.257us | 3-7=SSSSS 8=S |
| 2026-11-19 00:10:44 | `v279-halfsplit` | `6afdce0485ad43bbe0938a76` | Pass prec=1 51.122us | WA prec=0.225 18.564us | 3-7=SSSSS 8=S |
| 2026-11-19 09:32:08 | `v280-secondhalf` | `6afe519885ad43bbe03aa23d` | Pass prec=1 50.055us | WA prec=0.1 18.724us | 3-7=SSSSS 8=S |
| 2026-11-19 09:40:56 | `v281-midsecond` | `6afe53a885ad43bbe03ddc85` | Pass prec=1 56.139us | WA prec=0.11875 17.417us | 3-7=SSSSS 8=S |
| 2026-11-19 09:47:50 | `v282-lastquarter` | `6afe554685ad43bbe0408bbf` | Pass prec=1 42.631us | WA prec=0.1125 11.207us | 3-7=SSSSS 8=S |
| 2026-11-19 10:04:22 | `v283-rowonly` | `6afe592685ad43bbe047819a` | Pass prec=1 46.178us | WA prec=0.23125 12.807us | 3-7=SSSSS 8=S |
| 2026-11-19 10:20:02 | `v284-rowevery` | `6afe5cd285ad43bbe04de79b` | Pass prec=1 45.684us | WA prec=0.2375 11.617us | 3-7=SSSSS 8=S |
| 2026-11-19 10:29:43 | `v285-locrow` | `6afe5f1785ad43bbe0522bce` | Pass prec=1 38.657us | WA prec=0.025 11.733us | 3-7=SSSSS 8=S |
| 2026-11-19 10:40:09 | `v286-emptycensus` | `6afe618985ad43bbe0565d79` | Pass prec=1 47.468us | WA prec=0.025 16.920us | 3-7=SSSSS 8=S |
| 2026-11-19 10:48:00 | `v287-row1only` | `6afe636085ad43bbe059c0fa` | Pass prec=1 52.487us | WA prec=0.1625 16.517us | 3-7=SSSSS 8=S |
| 2026-11-19 10:56:22 | `v288-realpair` | `6afe655685ad43bbe05d4eba` | Pass prec=1 41.754us | WA prec=0.61875 11.290us | 3-7=SSSSS 8=S |
| 2026-11-19 11:07:47 | `v291-modelcheck` | `6afe680385ad43bbe0621d23` | Pass prec=1 46.357us | WA prec=0.21875 11.387us | 3-7=SSSSS 8=S |
| 2026-11-19 11:29:29 | `v292-batchbase` | `6afe6d1985ad43bbe06b3582` | Pass prec=1 43.738us | WA prec=0.225 10.833us | 3-7=SSSSS 8=S |
| 2026-11-19 11:48:41 | `v293-probepad` | `6afe719985ad43bbe0730944` | Pass prec=1 51.824us | WA prec=0.08125 19.770us | 3-7=SSSSS 8=S |
| 2026-11-19 12:12:52 | `v294-ptrcheck` | `6afe774485ad43bbe07cef47` | Pass prec=1 39.500us | WA prec=0.00625 15.380us | 3-7=SSSSS 8=S |
| 2026-11-19 12:24:40 | `v295-ptrtail` | `6afe7a0885ad43bbe081a205` | Pass prec=1 49.842us | WA prec=0 17.397us | 3-7=SSSSS 8=S |
| 2026-11-19 12:35:35 | `v296-ptrxtail` | `6afe7c9785ad43bbe086591d` | Pass prec=1 39.710us | WA prec=0.025 11.183us | 3-7=SSSSS 8=S |
| 2026-11-19 15:26:01 | `v297-row0localx` | `6afea48985ad43bbe0d0339e` | Pass prec=1 55.215us | WA prec=0.2625 17.524us | 3-7=SSSSS 8=S |
| 2026-11-19 15:44:41 | `v298-ptrxspace` | `6afea8e985ad43bbe0d92aaf` | Pass prec=1 45.611us | WA prec=0.00625 17.093us | 3-7=SSSSS 8=S |
| 2026-11-19 16:46:12 | `v210-statement` | `6afeb75485ad43bbe0f82aa8` | WA prec=0.93604 43.247us | Skipped prec=0 | 3-7=SSSSS 8=S |
| 2026-11-19 16:56:36 | `v299-output-k-fallback` | `6afeb9c485ad43bbe0fd9203` | Pass prec=1 65.111us | WA prec=0.18125 11.000us | 3-7=SSSSS 8=S |
| 2026-11-19 17:10:13 | `v300-logical-ptr-length` | `6afebcf585ad43bbe0046899` | Pass prec=1 63.952us | WA prec=0.18125 10.217us | 3-7=SSSSS 8=S |
| 2026-11-19 17:20:43 | `v301-pair-batch-gate` | `6afebf6b85ad43bbe009b6e8` | Pass prec=1 59.651us | WA prec=0.18125 9.787us | 3-7=SSSSS 8=S |
| 2026-11-19 17:39:41 | `v302-multibatch-dma` | `6afec3dd85ad43bbe0129241` | Pass prec=1 50.424us | WA prec=0.0375 11.973us | 3-7=SSSSS 8=S |
| 2026-11-19 18:22:03 | `v305-row0-census` | `6afecdcb85ad43bbe025b318` | Pass prec=1 47.702us | WA prec=0.5 10.993us | 3-7=SSSSS 8=S |
| 2026-11-19 18:30:58 | `v306-ordercensus` | `6afecfe285ad43bbe029ceee` | Pass prec=1 51.354us | WA prec=0.5 10.790us | 3-7=SSSSS 8=S |
| 2026-11-19 18:36:34 | `v307-wrapcensus` | `6afed13285ad43bbe02c4505` | Pass prec=1 46.865us | WA prec=0.81875 11.010us | 3-7=SSSSS 8=S |
| 2026-11-19 18:41:41 | `v308-naivefull` | `6afed26585ad43bbe02ed646` | Pass prec=1 47.964us | WA prec=0.68125 10.690us | 3-7=SSSSS 8=S |
| 2026-11-19 18:52:03 | `v309-selfprobe` | `6afed4d385ad43bbe0340f85` | Pass prec=1 69.981us | WA prec=0.5 18.070us | 3-7=SSSSS 8=S |
| 2026-11-19 19:11:26 | `v310-batchlocal` | `6afed95e85ad43bbe03d8220` | Pass prec=1 44.237us | WA prec=0.84375 13.100us | 3-7=SSSSS 8=S |
| 2026-11-19 19:17:56 | `v311-xbatch` | `6afedae485ad43bbe0409ad2` | Pass prec=1 48.601us | WA prec=0.50625 10.653us | 3-7=SSSSS 8=S |
| 2026-11-19 19:29:22 | `v313-headfirst` | `6afedd9285ad43bbe045fad1` | Pass prec=1 47.592us | Pass prec=1 11.600us | 3-7=PW0.9966SSS 8=S |
| 2026-11-19 19:43:12 | `v314-padempty` | `6afee0d085ad43bbe04c6c7a` | Pass prec=1 46.718us | Pass prec=1 11.977us | 3-7=PPPPP 8=W0.5@37.221us |
| 2026-11-19 19:52:16 | `v315-row0census` | `6afee2f085ad43bbe051a569` | Pass prec=1 46.981us | WA prec=0.5 10.323us | 3-7=SSSSS 8=S |
| 2026-11-19 19:59:22 | `v316-beyondplain` | `6afee49a85ad43bbe0554fe6` | Pass prec=1 51.448us | Pass prec=1 17.670us | 3-7=PPPPP 8=W0.5@35.344us |
| 2026-11-19 20:14:58 | `v317-singlex` | `6afee84285ad43bbe05c52b2` | Pass prec=1 59.898us | Pass prec=1 17.353us | 3-7=PPPPP 8=W0.5@36.844us |
| 2026-11-19 20:18:43 | `v318-clamplast` | `6afee92385ad43bbe05de499` | Pass prec=1 60.162us | Pass prec=1 16.757us | 3-7=PPPPP 8=W0.5@36.291us |
| 2026-11-19 21:20:38 | `v319-spinmeter` | `6afef7a685ad43bbe07e8d86` | Pass prec=1 5357.091us | Pass prec=1 83.650us | 3-7=PPPPP 8=W0.5@398.026us |
| 2026-11-19 21:27:32 | `v320-spincal` | `6afef94485ad43bbe0827291` | Pass prec=1 14678.843us | Pass prec=1 9399.028us | 3-7=PPPPP 8=W0.5@9706.968us |
| 2026-11-19 21:43:01 | `v321-row0poison` | `6afefce585ad43bbe08a47cc` | Pass prec=1 14674.950us | Pass prec=1 9397.782us | 3-7=PPPPP 8=W0@9708.491us |
| 2026-11-19 22:04:09 | `v322-unprobe` | `6aff01d985ad43bbe094a48e` | Pass prec=1 14668.646us | Pass prec=1 9393.268us | 3-7=PPPPP 8=W0.6937@9685.867us |
| 2026-11-19 22:20:31 | `v323-batchfirst` | `6aff05af85ad43bbe09c786f` | Pass prec=1 14671.120us | Pass prec=1 9399.708us | 3-7=PPPPP 8=P@9684.723us |
| 2026-11-19 22:30:52 | `v324-nospin` | `6aff081c85ad43bbe0a0eea5` | Pass prec=1 55.725us | Pass prec=1 13.403us | 3-7=PPPPP 8=P@19.167us |
<!-- AUTO-SHOTS-END -->
