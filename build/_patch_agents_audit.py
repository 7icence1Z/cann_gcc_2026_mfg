# -*- coding: utf-8 -*-
"""用 11-23 11:48 的反证审计修正 AGENTS.md §0.2/§0.3/§0.5/下一步/归档表。"""
import io, os

P = "AGENTS.md"
s = io.open(P, encoding="utf-8", newline="").read()
n0 = len(s.encode("utf-8"))


def sub1(old, new, tag):
    global s
    c = s.count(old)
    assert c == 1, "ANCHOR %s count=%d" % (tag, c)
    s = s.replace(old, new)
    print("  patched %s" % tag)


# ---- 1) §0.2：撤"空间索引已关闭"，给出容量/分箱依据 ----
sub1(
    """三格都**贴在向量 roofline 上**（0.156 cycle/元素）⇒ 2× 只能靠**换算法族**：
实现真正的**空间桶/网格**（题面本来就叫 grid scan，现在是"每查询暴力扫全部点"）。
⛔ 已被测死、别再走：FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）；fp16 打包（1e-3 判据贴边）；
**块 AABB 预筛（跳过率恒 `0.000` —— 点集在空间里均匀铺满，要剪枝必须先按空间重排点）**。""",
    """三格都**贴在向量 roofline 上**（0.156 cycle/元素）⇒ 2× 只能靠**换算法族**。

**⚠️ 「空间索引已关闭」这个说法 11-23 11:48 已被 [`2_roxy/CONTRADICTION_AUDIT_20261123.md`](2_roxy/CONTRADICTION_AUDIT_20261123.md) 撤销。**
真正被关死的只有**三种具体实现**：块级 AABB 预筛（跳过率恒 `0.000`）、`v511-f2cast` 一维 F2 桶（c4 无收益）、
`v576-qgrid-csr` 的**标量** qgrid 内层（本机 4.9× 慢）。它们分别只覆盖"块级盒"/"一维桶"/"标量内循环"。
**仍然开着、且是本项目最值钱的两条**：
① **query-tile 向量化** —— 现在的 `QM=512` 外层只省了 x 的 GM 重读，**查询维仍逐查询串行**跑算术+掩码+压实+写回
   （"查询块复用已做完"只对 x tile 成立）。这条路**不改候选顺序** ⇒ 不碰题面的扫描序 first-K 契约；
② **按空间重排点 + 4 B 下标表** —— 容量已按判题机 `n` 分箱算过（见 §0.3）：c4 `64–96 KB`、c6 `<32 KB` **放得下**，
   c5 `228–256 KB` **必须分段/压缩**。建表成本与候选密度仍是主要风险（`[UNVERIFIED]`）。

⛔ 另外这三条仍然不准再走：FMA 融进 `d2`（单次舍入改末位 ⇒ 必 WA）；fp16 打包（1e-3 判据贴边）；
块 AABB 预筛（点集在空间里均匀铺满，要剪枝必须先**按空间重排点**）。""",
    "0.2-space-index")

# ---- 2) §0.3：补判题机 n 分箱 ----
sub1(
    """③ `N ≥ 131072` 全 0；④ c1 有 `m=75`、每核 ≈3.75 条查询；c2/c8 是 `m=20`、`blockDim=20`（每核 1 条，延迟摊不掉）。""",
    """③ `N ≥ 131072` 全 0；④ c1 有 `m=75`、每核 ≈3.75 条查询；c2/c8 是 `m=20`、`blockDim=20`（每核 1 条，延迟摊不掉）。

**`n` 的判题机分箱（`v534-nruler`，sid `6b0246f185ad43bbe07cb710`，8/8 Pass，`[REAL PLATFORM]`，⚠️ 需与最新 `tbest` 同日复测）**：
**c4 `n ∈ [16384, 24576)`、c5 `n ∈ [57344, 65536)`、c6 `n < 8192`**；其余四格未知。
`m`：**c5 `m ≈ 5.1e3`**（`v438-pchunk`，sid `6b01048485ad43bbe0e4845a`，每查询约 10.5 个 2048 点块）—— **c4/c5/c6 的 `m`、`k` 仍未测，别当已知量**。
⇒ 旧文档里「单批所以 `n ≈ m`」「c4 `n ≈ 2.6e4`」是 **作废口径**（`build/research/c4/REPORT.md`、`build/research/bign/BIGN.md` 仍在用，别照抄）。""",
    "0.3-n-bins")

# ---- 3) §0.5④：写端改"局部关闭" ----
sub1(
    """4. **写端攒批三连全负**（`v381/v382/v383/v384`）；`NB` 一刀切（`v381-nb512` 只在 c6 赢、c4/c5 输一倍）。""",
    """4. **写端 = 局部关闭，不是全关**：`v381/v382/v383/v384` 三连全负、`v604-msbulk`/`v606-kk512` 在 c4/c5/c6 只差 `0.03%`、
   `v608` 空槽预填对 c3 无改善 ⇒ 关的是「QMc 收窄窗口」「靠空槽比例吃收益」「只换一种批量 `DataCopy`」这三种做法。
   **没测过**的是「命中先攒进 query-tile 的 UB、再按输出行分段落盘」⇒ 写端要**并进 query-tile 路径当配套阶段**，不单独立项。
   同时 `NB` 一刀切已否（`v381-nb512` 只在 c6 赢、c4/c5 输一倍）。""",
    "0.5-write-end")

# ---- 4) §0.5⑤：给 AABB 加"块级"限定，防止误读成整族关闭 ----
sub1(
    """   tensor-count `GatherMask`、per-query GM DMA of hits（`v378`）、`Cast`+bulk `Copy` 取出、`v380-notab` 无表跨步 DMA（2.5~3.5× 慢）。""",
    """   tensor-count `GatherMask`、per-query GM DMA of hits（`v378`）、`Cast`+bulk `Copy` 取出、`v380-notab` 无表跨步 DMA（2.5~3.5× 慢）。
   ⚠️ **空间侧只闭了三种具体实现**：**块级** AABB 预筛、**一维** F2 桶（`v511-f2cast`）、**标量** qgrid（`v576-qgrid-csr`）。
   **整族没闭**（见 §0.2）；**Cube / FixPipe 也只是模型结论**（无实测带宽、无语义通过记录）⇒ 低优先级未决，不许写成"已关"。""",
    "0.5-space-scope")

# ---- 5) 下一步：按审计的复核顺序重写 ----
old_next_start = "## 🎯 下一步（唯一还能过 33.5 的路）"
i0 = s.index(old_next_start)
i1 = s.index("## 📍 题面行号口径", i0)
new_next = """## 🎯 下一步（按 11-23 11:48 反证审计排，**不许再排成"只打 ms 三格"**）

审计给出的复核顺序（**不提交平台**，先在本机把能证的证掉）：

1. **复测 `v534` 的 `n` 分箱**（同一份输入、跑时间轮），确认 c4/c5/c6 的 `n` 区间在当前内核与当前判题数据上可重复。
   不复测就不许拿 `64–96 KB` / `228–256 KB` 做设计输入。
2. **联合约束**：用 `v438` 的扫描块数/命中数 × `v534` 的 `n` 区间，检查 c4/c5/c6 的候选密度是否自洽。
3. **写 query-tile 向量探针**（只改查询内层，保留现在的 x tile 外层，**先不叠空间索引**）：
   一个 query tile 对同一 x block 同时算多个 y，逐查询计数器维护 first-K，最后按查询写槽。
   必过逐字节对拍：fp32 / fp16 / D=2 / D=3 / `r=0` / 全命中 / 全不中 / `ignore_same_index` 开与关。
4. **三种内层对比**：现状逐查询标量 × query-tile 向量化 × 查询侧 CSR + 向量化候选。
   只有第 2/3 种在**与判题形状一致的 fixture** 上形成**量级**收益，才动判题额度。
5. Cube 只在 1–4 都解释不了 c4/c5/c6 时，才做 **FixPipe 有效带宽探针**（先测后写）。

**判据没变**：预期均分增益 > +0.5 才发；每步都要过 `_suite_vec`（29 用例）且保持 8/8 Pass。
**现状提醒**：四个 µs 格已在结构地板（§0.1 四刀分解），它们的剩余空间在噪声里 ⇒ 单发读不出，别再指望。

---

"""
s = s[:i0] + new_next + s[i1:]
print("  patched next-step block")

# ---- 6) 归档表：补 DOC_MAP 与 2_roxy ----
sub1(
    """| [`build/overnight/ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md) | **本文件 11-20 及以前的全部截面块**（第 173 炮 / 11-20 两个截面 / 11-18 / 11-17）逐字 |""",
    """| [`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md) | **全仓文档总账**：权威顺序 / 现状数字 / 快照冻结日期 / 今日作废的 8 条旧说法 / 5 条未决 |
| [`build/overnight/ARCHIVE_AGENTS_1120.md`](build/overnight/ARCHIVE_AGENTS_1120.md) | **本文件 11-20 及以前的全部截面块**（第 173 炮 / 11-20 两个截面 / 11-18 / 11-17）逐字 |
| [`2_roxy/CONTRADICTION_AUDIT_20261123.md`](2_roxy/CONTRADICTION_AUDIT_20261123.md) | 11-23 的反证审计，**撤销 5 条"终局"结论**（空间索引族未闭 / query-tile 未验 / 写端局部关闭 / Cube 未决 / `0.0405` 不可反推） |""",
    "archive-table")

# ---- 7) 体例说明：指向 DOC_MAP ----
sub1(
    """> 更早的两份归档：[`ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md)、
> [`ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md)。""",
    """> 更早的两份归档：[`ARCHIVE_AGENTS_1119.md`](build/overnight/ARCHIVE_AGENTS_1119.md)、
> [`ARCHIVE_AGENTS_1118.md`](build/overnight/ARCHIVE_AGENTS_1118.md)。
> **全仓 200+ 个 `.md` 哪份算数：[`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md)**（含今日作废的 8 条旧说法）。""",
    "header-pointer")

io.open(P, "w", encoding="utf-8", newline="").write(s)
n1 = len(s.encode("utf-8"))
print("AGENTS.md: %d B -> %d B" % (n0, n1))
assert n1 < 40000, n1
ctrl = [c for c in s if ord(c) < 0x20 and c not in "\n\r\t"]
assert not ctrl, ctrl
# 过期断言体检
for bad in ["基点 = 第 161 炮", "衍生均分 25.05", "现到 `v385`"]:
    assert bad not in s, bad
print("clean")
