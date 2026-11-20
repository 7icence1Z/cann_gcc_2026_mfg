# 发射前 checklist（一页纸）—— 2026-11-18 00:00 之后的队列

> 📌 **时效声明（2026-11-18 14:1x 加；正文一字未改）**
> 本文是 **11-17 18:3x 的「发射前一页纸」** 的快照，**不是现状**。
> 现状只看三处：[`AGENTS.md`](../AGENTS.md) 顶部 🟢 块 · [`build/anchor/ANCHOR_REPORT.md`](../build/anchor/ANCHOR_REPORT.md) §13–§15 · [`build/shotlog.tsv`](../build/shotlog.tsv)。
> 本文**仍然有效**的部分：发射前的固定动作（S1–S6 门禁、字节数体检、LF 体检）。**点名表与队列部分已死**，别照它发炮。
> 全量文档索引（哪些活的、哪些只是历史）：[`build/DOCS_INDEX.md`](../build/DOCS_INDEX.md)。

> 每一炮按「点名 → 逐项打勾 → 才允许 `submit`」。**但等级不同：不是每项都能一票否决。**
> 自动体检：`python build\shapemeter\preflight.py`（只读，一次把 `[1]`–`[7]` 全部打出来，
> 含每包一行 **`S6: PASS | FAIL(最近=xxx, 距离=N 元素)`**，输出存 `build/shapemeter/_preflight_new.txt`）。

## 0. 严重度分级（2026-11-17 18:40，按 lead 18:30 指令重排）

| 等级 | 项 | 判据（00:00 时 10 秒内可判） | 不通过时 |
|---|---|---|---|
| **阻断** | `S1` pack_gate、`S2` 文件集/大小、`S3` numstat 单变量 | 三项必须全 OK | **不许发**，没有例外（这三个错 = 编译不过/传错文件/改了两件事） |
| **半阻断** | `S6` 语义格 | `preflight.py` 第 `[7]` 行写 `S6: PASS` ⇒ 直接发；写 `S6: FAIL(最近=…, 距离=N 元素)` ⇒ 必须 **(a)(b)(c)** 三项齐备 | 缺任何一项 ⇒ 不发；**但"S6 FAIL"本身不是禁令** |
| **非阻断** | `S4` 本地 `64/519` | 本批**每个包**都是 `64/519`（内置参考 = 闭窗 + 全局号，与题面字面一致；这是个**已知常量冲突**，对区分假设零信息） | 只记录，不进决策 |

**S6 FAIL 的三项放行条件（缺一不发）：**

- **(a)** 最近格**名字 + 元素距离**已写进该包 `NOTES.md`（`preflight.py` 第 `[7]` 行直接给这两个数）；
- **(b)** 差距由**单一**语义差异解释（"大概因为…"不算；必须能指出矩阵缺哪个维度、差在哪几条用例上）；
- **(c)** `B==1` 的 501 条与基线**逐位同一**（用例 1 已 Pass 的路径按构造不受影响）。

> 为什么 S6 只能"半阻断"：我们**故意**在打矩阵里没有的语义（`v199` 的 row0、`v196b`/`v197` 的探针）。
> 如果要求 S6 全绿，等于宣布这批包一个都不能发 —— 那才是异常。反过来，`v198`/`v200`/`v192` 这种
> **矩阵里有格**的包，S6 必须 PASS，不许用 (a)(b)(c) 蒙过去。

## 1. 点名表（顺序 = `build/overnight/FIRE_1118.md` §1 第六次排序）

| 次序 | 包 | 门禁 | S6（最近格 / 距离） | 备注 |
|---|---|---|---|---|
| #1 | `ops/radius/v198-localj` | **PASS** | **PASS** `suffix-attrlocal-local-scan` 0 | 只改 row1 → 局部号 |
| #2 | `ops/radius/v200-pystart` | **PASS** | **PASS** `suffix-attrlocal-global-pystart` 0 | 底座 **v115** + 2 行（起点 `py[b]`）；**双变量副作用**（剔除变全局）已在 NOTES §3 |
| #3 | `ops/radius/v192-equalbatch` | 待重跑（18:4x 前结论 S6 PASS） | **PASS** `suffix-equalbatch-globalj` 0 | 落批映射假设；对用例 1 按构造零风险 |
| #4 | `ops/radius/v196b-emeter-end` | 见 `_gate_v196b.u8.txt`（`probe` 语义） | FAIL `full-attrlocal-local-scan` **1097** | 探针包，读 `E` + 判 row0 坐标系；(a)(b)(c) 见 NOTES |
| #5 | `ops/radius/v197-mmeter` | 见 `_gate_v197.u8.txt` | FAIL `closed-attr-global-scan` **1096** | 探针包，读 `K`；探针本身故意写哨兵值 ⇒ 最近格无意义，(b) 靠"输出是探针编码" |
| #6 | `ops/radius/v199-localboth` | S1/S2/S3 绿；S6/S4 构造性 FAIL | FAIL `suffix-attrlocal-local-scan` **243**（次近 284） | row0+row1 都局部号；243 全是 `yb≠0` 批上的**纯 row0 差**，见 NOTES |
| #7 | `ops/radius/v195-nearestk` | 见 `_gate_v195*.txt` | FAIL `suffix-attrlocal-global-dist` **316** | ⚠️ NOTES 里的"12/12 逐元素 0 差"是**自建 IO 用例**上的结论；在 S6 这 12 条上有 316 处不同（差在 `by>1` 门控：`by==1` 走 scan 语义）⇒ (b) 要按这个口径写，别照抄 NOTES |

> `v201`（#8）只在 ①(`v198`/`v199` 系) 与 ②(`v200`) 两条线**都还活着**时才建，本表不含。

## 2. 六项核对（每炮都做，逐字打勾）

| # | 项 | 怎么查 | 通过判据 |
|---|---|---|---|
| 1 | **LF / CRLF** | `preflight.py` 第 `[1]` 行 | **上传的 4 个文件必须 0 处 `\r\n`**（远端 `bash: $'\r'`）。非上传文件（CMakeLists / README / NOTES）只报数、不阻断 |
| 2 | **字节数** | `preflight.py` 第 `[2]` 行 | 上传 4 文件合计 < **399360 B**（390 KB 悬崖）；本批最大 23613 B，安全 |
| 3 | **`numstat` 单变量** | `preflight.py` 第 `[3]` 行，或 `git diff --no-index --numstat <基线> <包>` | 与 NOTES 里写的数**一模一样**；多一行就说明动了别的东西 ⇒ **停** |
| 4 | **门禁 RESULT** | `python tools\pre_submit.py ops\radius\<包> --base ops\radius\v115-suffixlocal [--semantics probe --ref none] [--cell <格>]` | `RESULT: PASS 可以提交`。⚠️ **`--base` 必须写全 `ops\radius\v115-suffixlocal`**：写成 `v115` 时门禁**静默跳过 S3**（不报错），看着像没差异 |
| 5 | **`workspace_bytes == 0`** | `preflight.py` 第 `[5]` 行 | `currentWorkspace[0] = 0;` 存在（4 个新包实测都 OK） |
| 6 | **文件齐备** | `preflight.py` 第 `[4]` 行 + 门禁 S2 | 上传集 4 个：`op_host/radius.cpp`、`op_kernel/radius.cpp`、`op_kernel/radius_tiling.h`、`op_kernel/tiling_key_radius.h`；含 3 个 CMakeLists + README 共 8 个齐备 |

附加三条（本批已知、容易踩）：

- **禁用词**：`PRINTF` / `getenv` / `printf(` 必须为 0（第 `[6]` 行，4 个新包都 OK）。
- **读数三要素**：发射后必须留 **sid + 用例 1（Pass + µs）+ 用例 2（precision + µs）**；
  `tools/cannjudge.py submit` 会自动登记，发完当场跑 `python tools\shots_verify.py`。
- **S6 那句要抄进发射记录**：`S6: PASS` 或 `S6: FAIL(最近=…, 距离=N 元素)` 直接抄 `preflight.py` 第 `[7]` 行，
  不许临场重算、不许改口径。

## 3. 发射时的读法纪律（不许临场改）

1. **只有 `1.00000` 算成功。** 中间值只能**否证**，不能证明方向。
2. 中间值只能与**同一夜重交的 `v115` 对照炮**比方向（用例 2 每次提交重随机，同族散布 0.34–0.70）。
3. `precision ≠ 1` 时**禁止**用它给假设排序、禁止任何绝对槽数换算（分母未验证）。
4. `v198` = 1.0 ⇒ `v199` 不必发；`v200` = 1.0 ⇒ 收工。未中 ⇒ 按 #3 起走，别跳。
5. 每炮发之前回答一句：**"相对上一炮，唯一变量是哪一行？"** 答不出就别发（教训 10）。
6. `S6: PASS` 只证明「kernel ≡ 这一格」，**不证明**「这一格 = golden」——归因边界别写错。

## 4. 现存证据文件（发射前不用重跑）

| 文件 | 内容 |
|---|---|
| `build/shapemeter/_preflight_new.txt` | 4 个新包 `[1]`–`[7]` 全表（含每包 `S6:` 行） |
| `build/shapemeter/_gate_v198.u8.txt` | v198 门禁全文（PASS） |
| `build/shapemeter/_gate_v200_new.u8.txt` | **v200 门禁全文（六项全 OK，PASS）** |
| `build/shapemeter/_gate_v200_raw.txt` / `_gate_v199_raw.txt` | v200（旧底座 **v198** 版）/ v199 的旧门禁（S6/S4 构造性 FAIL，已被取代/保留对照） |
| `build/shapemeter/_gate_v196b.u8.txt` | v196b 门禁全文（`probe` 语义） |
| `build/shapemeter/_casediff_v200_v115_new.txt` | **v200(新) vs v115**：`B==1` 0/501 差；`B>1` 5/17 差（65/47/27/21/2） |
| `build/shapemeter/_casediff_v198_v200.txt` | 旧 v200（底座 v198）单变量隔离记录 |
| `build/shapemeter/_cell_before_*.txt` / `_cell_after_*.txt` / `_s6_regress.py` | **新语义格的 S6 无回归证明**（v115 / v169 / v192 三个包 49 个既有格逐个未变） |
| `build/shapemeter/_ref_selftest_after.txt` | `tools/radius_ref.py --selftest`（24/24，含 numpy↔标量对拍） |
| `build/shapemeter/_s6_v200_default.txt` | v200 默认 S6（最近格 = 新格，0 差） |
| `build/shapemeter/REPORT.md` | 全部可引用事实（含 v193 作废说明） |
