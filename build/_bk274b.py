"""v274 回填（续）：FIRE §4.54 / REPORT §9 / AGENTS 额度+🟣⑥（NOTES §5 上一脚本已写）。"""

import io

SID = "6afd981485ad43bbe02e7940"
T1 = "47.444"
T2 = "17.243"
WHEN = "2026-11-18 20:20:36"

FIRE_ADD = """## §4.54 第 47 炮 `v274-hoccupied`（{WHEN}）—— 占用探针首战：**槽位一致只有 65%**

| 项 | 读数 |
|---|---|
| 用例 1 | **`Pass`，`{T1} µs`** |
| 用例 2 | **`WA`，`prec = 0.325`**（= `104/320`），`{T2} µs` |
| 用例 3–8 | `Skipped` |

**89 发里第一个"只量占用、不量 `row1`"的读数**：`row1` 全写 `-2`（不在值域 `[-1, n-1]`）⇒ `matched` 只可能来自 `row0`
⇒ `p = A/(2E)`，`A` = 两边占用一致的槽数。一条代数式，零自由参数。
本机校验：`gate ON` 7/7 用例 `p == A/(2E)` 逐位相等、`row1` 全 `-2`、`row0` 与底座逐位相同；
`gate OFF`（`m·k == 2400`、`bx == by == 1`）与 `v218` **逐元素全等**（[`build/after273/val_v274.py`](../../build/after273/val_v274.py)）。

- **`A = 0.65E`、`Σ|n_i − g_i| = (1 − 2p)E = 0.35E`** ⇒ 平均每查询填几个槽，我们与 golden 差 `0.35K`。
- **该发天花板 `2A/(2E) = 0.65`** ⇒ `row1` 就算一个不差也只能 0.65 ⇒ **本发失败与 `row1` 无关**（实测，不是推理）。
- 预登记三支（`p ≥ 0.45` / `0.36–0.45` / `< 0.36`）**命中第三支**，按登记执行：**停止在 wrap 族上调 `row1`**。
- **派生硬界**：内核池 = 全部 `n` 个点（`[xb,n)` ∪ `[0,xb)`），同 `r`、同 `K` 上限 ⇒ `n_i ≥ g_i`
  ⇒ `Σ|n−g| = F − G` ⇒ **`G = F − 0.35E ≤ 0.65E`**：**golden 这一发最多填 65% 的槽**，低于 `v255` 那发的 `0.85E`
  ⇒ `G` 是**逐发重抽的数据量**。若同时成立 `F = E`（我们每查询都填满），则 `G = 0.65E` 恰成立。
- 跨发只作量级：`v218` 的 `0.7125` ⇒ 那一发 `A ≥ 0.7125E`；`v247` 的 `0.81875` ⇒ `A ≥ 0.81875E`
  ⇒ `A/E` 在 **0.65–0.82** 摆动，跨发一律不许做差（同字节噪声 ±0.18–0.225 的老纪律照旧）。
- **下一发候选 = 写全 `-1` 探针**：一个槽都不填 ⇒ `matched = 2(E − G)` ⇒ **`p = 1 − G/E`**，零前提直接量 golden 填充率。
  预登记：`p ≈ 0.35` ⇒ 坐实 `F = E`、`G = 0.65E`；`p ≈ 0.15` ⇒ `G = 0.85E` ⇒ 上面那条"池 ⊇ golden 池"的链条有断点，先查前提而不是改语义。

**额度**：当日 **47/50**，剩 **3**。节奏：距第 46 炮（19:23:44）**56 min 52 s** ✓（下限 10 min）。
**台账**：`build/shotlog.tsv` 89/89（`python tools/shots_verify.py` exit 0）；本包 `NOTES.md` §5 记本炮 sid。
"""

REPORT_ADD = """## §9 第 47 炮 `v274-hoccupied`（{WHEN}，sid `{SID}`）：占用量尺落地 —— **65%**

**设计**：`row0` 一位不改（命中写 `i`、空槽写 `-1`），`row1` 的**全部** `k` 个槽改写 `-2`；门控 `!(m·k == 2400 && bx ≤ 1 && by ≤ 1)`。
⇒ `matched` 只可能来自 `row0` ⇒ `p = A/(2E)`。本机 `gate ON` 7/7 逐位相等、`gate OFF` 与 `v218` 逐元素全等。

| 项 | 读数 |
|---|---|
| 用例 1 | `Pass` `{T1} µs` |
| 用例 2 | `WA` `0.325`（`104/320`），`{T2} µs` |

### 9.1 三个数（都是恒等，不是估计）
1. `A = 2pE = 0.65E` —— 占用一致的槽。
2. `Σ|n_i − g_i| = (1 − 2p)E = 0.35E` —— 每查询填充个数的平均差 `0.35K`。
3. 天花板 `2A/(2E) = 0.65` —— **本发与 `row1` 无关**，这一条从"推理"升级为"实测"。

### 9.2 派生（引用时必须带前提）
前提：内核扫全部 `n` 个点、与 golden 同 `r`、同 `K` 上限 ⇒ `n_i ≥ g_i`。
于是 `Σ|n−g| = F − G` ⇒ **`G = F − 0.35E ≤ 0.65E`**：golden **这一发**最多填 65% 的槽。
`v255` 那发量到 `G = 0.85E` ⇒ **`G` 是逐发重抽的数据量**，不能当结构常量用（与 18:0x 判"锚点尺不可裁决"同向）。
若再有 `F = E`（每查询都填满 `K`），则 `G = 0.65E` 恰好成立 —— 这两支由下一发（写全 `-1`，读 `p = 1 − G/E`）分开。

### 9.3 对"占用 vs `row1`"这条主线的判决
- wrap 族（`v218` 家族）**天花板 0.65**（本发）与 **≥0.7125**（`v218` 自己那一发）说明 `A/E` 在 0.65–0.82 摆动
  ⇒ 占用是**数据量级**的量，不是常量；"把 `row1` 调对就该过"在这一发上被直接否定。
- 闭窗族（`v202`）的占用只有 `A ≤ 2pE = 0.3375E`（由它自己的 `0.16875` 反解，是上界不是测量）
  ⇒ **两族里 wrap 最好，但仍只有 65%。**
- ⇒ **下一步的变量是"每查询填几个槽"，不是"填什么值"。** 这是本轮唯一可执行的结论。

### 9.4 额度与下一步
当日 **47/50**，剩 **3**。下一发候选（按价值）：
① **写全 `-1` 探针**（`p = 1 − G/E`，零前提量 golden 填充率，一发即可分开 `F = E` 与"链条断点"两支）；
② 同一探针换闭窗底座（把 `A ≤ 0.3375E` 的上界换成实测）；
③ FP32 锁舍入（文档自己也写不承诺过 TP2，仍是"最后一发清扫"）；
④ 真 CANN 通道回放 —— **本机无 CANN/NPU，仍阻塞**。
"""


def patch(path, pairs, must_append=None):
    with io.open(path, "r", encoding="utf-8", newline="") as f:
        text = f.read()
    assert "\r\n" not in text, path
    for old, new in pairs:
        assert text.count(old) == 1, (path, text.count(old), old[:70])
        text = text.replace(old, new)
    if must_append:
        if not text.endswith("\n"):
            text += "\n"
        text += "\n" + must_append.replace("{WHEN}", WHEN).replace("{SID}", SID) \
                                .replace("{T1}", T1).replace("{T2}", T2)
    ctrl = [c for c in text if ord(c) < 0x20 and c not in "\n\t"]
    assert not ctrl, ctrl
    with io.open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print("%-42s %7d B" % (path, len(text.encode("utf-8"))))


patch("build/overnight/FIRE_1118.md", [], FIRE_ADD)
patch("build/after273/REPORT.md", [], REPORT_ADD)

AG = "AGENTS.md"
QUOTA_OLD = "**额度：11-18 当日已用 46/50（截至 19:23:44 第 46 炮），剩 4 次；节奏下限 10 min（见下方 10:06 块）。**"
QUOTA_NEW = "**额度：11-18 当日已用 47/50（截至 20:20:36 第 47 炮），剩 3 次；节奏下限 10 min（见下方 10:06 块）。**"

B6_OLD = ("> **⑥ 下一发（若发）= `H_occupied` 探针**：`row0` 照写（命中 `i`、空 `-1`）、**`row1` 全写 `-2`** ⇒ `p = A/(2E)` 精确等于占用一致率（**本机 7/7 逐槽校验相等**，[`build/after273/val_occupied.py`](build/after273/val_occupied.py)），天花板 `= 2p`。预登记：`p ≥ 0.45` ⇒ 占用基本对；**`p < 0.36` ⇒ 占用差 >28%，立即停止调 `row1`**。FP32 锁舍入降为\"最后一发清扫\"（文档自己也写不承诺过 TP2）。")
B6_NEW = ("> **⑥ 已发：`v274-hoccupied`（第 47 炮，20:20:36，sid `6afd981485ad43bbe02e7940`）**：`row0` 照写、`row1` 全写 `-2` ⇒ `p = A/(2E)` 精确。实测 用例 1 `Pass 47.444 µs`、用例 2 **`0.325` ⇒ 占用一致只有 65%、`Σ|n−g| = 0.35E`**，命中预登记第三支 ⇒ **停止调 `row1`**（本发天花板 `0.65`，与 `row1` 无关）。本机 7/7 校准 + 门控关时与 `v218` 逐元素全等（[`build/after273/val_v274.py`](build/after273/val_v274.py)）。派生：内核池 ⊇ golden 池 ⇒ `n_i ≥ g_i` ⇒ **`G = F − 0.35E ≤ 0.65E`**（golden 本发最多填 65%，而 `v255` 那发是 85% ⇒ `G` 逐发重抽）。**下一发 = 写全 `-1` 探针**（`p = 1 − G/E`，零前提量 `G`）。")

HDR_OLD = "> # 🟣 19:5x 反证轮 + 20:3x **`tp2-after-v273` 复核轮（0 炮，仍 46/50）**：**瓶颈是槽位占用，不是 `row1`**"
HDR_NEW = "> # 🟣 19:5x 反证轮 + 20:3x 复核轮 + 20:2x **`v274-hoccupied` 占用量尺（第 47 炮）**：**瓶颈是槽位占用，不是 `row1`**"

patch(AG, [(QUOTA_OLD, QUOTA_NEW), (B6_OLD, B6_NEW), (HDR_OLD, HDR_NEW)])
with io.open(AG, "r", encoding="utf-8") as f:
    txt = f.read()
raw = io.open(AG, "rb").read()
print("AGENTS bytes", len(raw), "CRLF", raw.count(b"\r\n"), "headroom vs 65536",
      65536 - len(raw), "vs 65141", 65141 - len(raw))
print("tail:", repr(txt[-30:]))
