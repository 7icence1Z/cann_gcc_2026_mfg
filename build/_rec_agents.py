# -*- coding: utf-8 -*-
"""AGENTS.md: correct the stale headline + persist the two hard facts from shot 41."""
from pathlib import Path

p = Path('AGENTS.md')
t = p.read_text(encoding='utf-8')
assert '\r\n' not in t, 'AGENTS.md has CRLF'

EDITS = [
    ("已连跑 84 炮（`build/shotlog.tsv` 84/84 三要素齐全",
     "已连跑 86 炮（`build/shotlog.tsv` 86/86 三要素齐全"),
    ("11-18 当日 42 炮）", "11-18 当日 44 炮）"),
    ("**额度：11-18 当日已用 42/50（截至 17:25:10 第 39 炮），剩 8 次；",
     "**额度：11-18 当日已用 44/50（截至 17:58:51 第 41 炮），剩 6 次；"),
    ("且判题遇首个失败即停，所以用例 3–8 全部 `Skipped`，总分被压住。**",
     "**判题并不在首个失败处停**（用户 2026-11-18 17:5x 平台逐炮实证：`v267` 停在 TP5、`v249` 停在 TP6，"
     "而两者 TP2 都是 WA）⇒ 8 个用例每次都跑完，`Skipped` 只是首败后各列的**显示标记**；"
     "用例 2 不过时 TP3–8 的时间/精度都不回传，总分被压住。**"),
]

for old, new in EDITS:
    n = t.count(old)
    assert n == 1, f'{n} occurrences: {old[:60]}'
    t = t.replace(old, new)

BLOCK = """# 🔴 2026-11-18 18:0x **锚点尺（`v255`–`v271` 哨兵窗族）判定为"不可裁决"——停止一切哨兵窗炮**
>
> 第 41 炮 `v271-fullfill`（sid `6afd76db85ad43bbe0eeff57`，17:58:51）：用例 1 `Pass 40.106 µs`、用例 2 **`0.30625`**（`matched = 98`）。
> 设计 = `v255` 单变量（中窗 `[⌊m/4⌋,⌊m/2⌋)` 的 `row0` 哨兵从 `i` 换成 `-1`），预登记 `0.375 / 0.45 / 0.5`，**实测低于最低点 `0.069`** ⇒ 预登记落空。
> 两支解释**都杀掉尺子**：
> ① **`F`（golden 当次活槽数）跨炮稳定** ⇒ `F_Q = (136−98+40)/2 = 39`（中窗 97.5% 活），而 `F_P+F_R = 97` 与 `v257`/`v258` 的"顶满 = 120"**差 23 槽** ⇒ 三发互斥；
> ② **`F` 每炮重抽**（活槽数含"零命中查询整段不写"，是**数据量**不是结构量）⇒ 跨炮代数一律不成立。
> ⇒ 无论哪支，"死槽 `0.15E` 的几何"都**不是可裁决对象**。**作废**：`v262-bandredo`、H-A/H-B 分离炮、`D2` 值扫描、任何新哨兵窗。
> ⇒ 唯一仍成立的正面证据是同字节对 `v260`/`v262` 的 `Δ = 0`，但它给不出噪声上界。
> ⇒ **保留**：`m₂ = 20`（`v258` + `v264` 反解）、活槽总量 `0.85E`（`v255` 单发）、`K` 零证据、用例 1 的 `Pass` 与天花板算术照旧。
> ⇒ 详情 `build/overnight/FIRE_1118.md` §4.52、`ops/radius/v271-fullfill/NOTES.md` §8。
>
> **顺带定案的一条判题规则（用户 17:5x 平台实证）**：**判题不会在首个失败用例处停止** —— `v267` 在 TP5 超时、`v249` 在 TP6 超时，两炮的 TP2 都是 WA，说明 8 个用例每次都跑完。
> ⇒ ① `Skipped` 是首败之后各列的**显示标记**，不是"没执行"；② 反过来说，**TP2 失败时 TP3–8 的结果拿不回来**，所以"先让 TP2 Pass"仍是唯一通路；③ `TP2_RANDOM_AUDIT.md` §4.1 那条"TP8 有时间 ⇒ 该队 TP1–TP7 全 Pass"**作废**；④ H4（golden 非确定）仍死，但只靠 TP2 自身 `tbest 6.567 µs` 这条腿，不靠"停"假设。

"""

anchor = "# 🕐 2026-11-18 10:06 **提交节奏新规（用户指令，取代过夜规则）**"
assert t.count(anchor) == 1
t = t.replace(anchor, BLOCK + anchor)

p.write_text(t, encoding='utf-8', newline='\n')
b = p.read_bytes()
print('AGENTS.md', len(b), 'B  CRLF=', b.count(b'\r\n'), ' ctrl=', [hex(c) for c in b if c < 0x20 and c not in (0x0A, 0x09)])
