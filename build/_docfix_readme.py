# -*- coding: utf-8 -*-
"""README.md §0 换成现状；CONTRACT.md 顶部加"哪些节还有效"的时效声明。"""
import io

def rd(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        t = f.read()
    assert '\r\n' not in t, p
    return t

def wr(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    with io.open(p, encoding='utf-8', newline='') as f:
        back = f.read()
    assert '\r\n' not in back, p
    bad = [c for c in back if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad[:5])

def rep(t, old, new, n=1):
    c = t.count(old)
    assert c == n, 'want %d got %d: %r' % (n, c, old[:70])
    return t.replace(old, new)

# ---------------- README.md ----------------
P = 'README.md'
t = rd(P)
new0 = '''## 0. 一句话现状（2026-11-18 14:1x —— **本节已重写；下面 §0.1 起的"17 炮/0.70/v115 最佳"全部过时**）

**04 Radius 已连跑 78 炮**（`build/shotlog.tsv` 78/78 三要素齐全，`python tools/shots_verify.py` exit 0）：
用例 1 稳定 **Pass**（36–53 µs，tbest 9.163 ⇒ 约 **4×**），用例 2 **从未到 1.0**，
历史最高 **`0.81875`**（第 23 炮 `v247-onecore`）。索引类输出只有 `precision == 1.0` 算 Pass，
且判题遇首个失败即停 ⇒ 用例 3–8 至今全部 `Skipped`，总分被第一处失败压住。
今日（11-18）已用 **36/50**，剩 **14 炮**；**相邻两炮间隔下限 10 min**（过夜的 ≥30 min 已结束生效）。

**用例 2 的死结已经不是"语义未知"，而是"覆盖率缺一条带 + `row1` 语义未定"两件事：**

| 项 | 现状 | 来源 |
|---|---|---|
| 活槽（`row0` 能与 golden 对上的槽） | `136/160 = 0.85E` ⇒ `p = 0.425` | `v255-row0` 锚点尺 |
| 死区 | **一条连续查询带 `[0.35m, 0.50m)`**（宽 `0.15m`，右端正好卡 `m/2`） | `v257/v258/v260` 三炮联立 |
| 带外 `row0 = i` | **100% 对得上** | 同一套尺子 |
| 带内 `row0` | 既不是 `i`、也不是 `i − py[b]`（**成因未定**） | `v256` 全表单变量只读 `0.0125` |
| `row1` 坐标系 | **仍未被干净测过** —— 唯一剩下的语义维度 | `v191` = 0.45 是脏包 |
| 结构天花板 | `p_max = 0.85 × 0.99375 = 0.845`；`v247` 的 `0.8175` 已是它的 **97%** | — |

⇒ **现行出炮依据只看三处**：[`AGENTS.md`](AGENTS.md) 顶部 🟢 块 ·
[`build/anchor/ANCHOR_REPORT.md`](build/anchor/ANCHOR_REPORT.md) §13–§15 · [`build/shotlog.tsv`](build/shotlog.tsv)。
⇒ **全部文档哪些活的、哪些只是历史**：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)。

### 0.1 以下为 2026-11-17 10:30 的原文（保留作历史，**读数与结论均已过时**）

'''
old_start = '## 0. 一句话现状（2026-11-17 10:30）\n\n'
t = rep(t, old_start, new0)
wr(P, t)
print('OK  README.md -> %d B' % len(t.encode('utf-8')))

# ---------------- ops/radius/CONTRACT.md ----------------
P2 = 'ops/radius/CONTRACT.md'
t2 = rd(P2)
ban = '''> 📌 **时效声明（2026-11-18 14:1x 加；正文未改）**
> 本卡分两种内容，**待遇不同**：
> - **§1–§6 的契约转写** —— **仍然有效**，它是把题面 20 条落成可检验行为的正本（冲突时以题面 `data/statements.md` 为准）。
> - **`§7` 起的"状态 / 读数 / 最佳交付物"** —— **截至 2026-11-17 10:2x（17 炮）**，其中
>   "用例 2 卡在 `0.70`"、"`v115-suffixlocal` 是最佳交付物"、"12 格全试最好 `0.70`"、"`Σy = 1830` 槽"
>   **全部已被 78 炮取代**（现最高 `0.81875`；`v115` 的 `0.70` 是**当时那一炮的抽签**，不是天花板）。
> 现状只看：[`AGENTS.md`](../../AGENTS.md) 顶部 🟢 块 · [`build/anchor/ANCHOR_REPORT.md`](../../build/anchor/ANCHOR_REPORT.md) §13–§15 · [`build/shotlog.tsv`](../../build/shotlog.tsv)。
> 文档索引：[`build/DOCS_INDEX.md`](../../build/DOCS_INDEX.md)。

'''
anchor = '---\n\n## 1. 语义（一句话）'
t2 = rep(t2, anchor, ban + anchor)
wr(P2, t2)
print('OK  CONTRACT.md -> %d B' % len(t2.encode('utf-8')))
