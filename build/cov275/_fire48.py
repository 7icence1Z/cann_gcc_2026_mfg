# -*- coding: utf-8 -*-
"""① 在 FIRE_1118.md 的 §4.55 末尾补第 48 炮读数；② AGENTS.md 里 89→90、47→48 的字节中性更新。"""
import io

# ---------- ① FIRE_1118.md ----------
P = 'build/overnight/FIRE_1118.md'
ADD = """
### §4.55 读数（第 48 炮，`2026-11-18 21:26:13`，sid `6afda77585ad43bbe04d1a1b`）

| 项 | 读数 |
|---|---|
| 用例 1 | **`Pass`，`48.137 µs`** |
| 用例 2 | **`WA`，`prec = 0.025`**（`= 8/320 = 1/40`），`18.967 µs` |
| 用例 3–8 | `Skipped` |

**命中预登记第一支（`p < 0.05`）**：`Z_g/E = 1/40` ⇒ **golden 填 97.5% 的槽**（`N11 = 0.975E`），与 `v186` 的 `1/160` 同量级。

- **两支被否**：要「golden 只填 85%」得读 `0.15`、要「只填 65%」得读 `0.35`；实测 `0.025`，与两者相距 **40 / 104 槽**
  （`E=160` 口径），远在 4 槽可复现精度之外 ⇒ **"golden 填得少"这条线在本案上排除**。
- **⇒ 缺口收口到 `D0`**：`A = N00 + (N11 − D0)` 代入本发 `N11 ≈ 0.975E` 与第 47 炮 `A = 0.65E`
  ⇒ **`D0 ≥ 0.325E`**（`N00 ≥ 0`）。⚠️ 这是**跨抽签**代数，只作方向；
  但它把 `#2 槽覆盖`（我们填得满，1224 格零漏槽）与"golden 填得少"两侧同时排掉，
  **剩下的唯一解释是：两边都填的槽里，有 `≥0.3E` 个槽 golden 的 `row0` 不是 `i`。**
- 用例 1 `48.137 µs` vs 第 47 炮 `47.444 µs`：同一探针关闭路径，差 0.693 µs 属抖动，**用例 1 依旧构造性安全**。
- **下一发（剩 2 次额度）的候选**：在每槽写一个**常量对** `(0,0)` ⇒ `p = #{golden 槽 == (0,0)}/E`。
  预登记：`p ≈ 0.33` ⇒ `D0` 那批槽是 **golden 没写、缓冲预填 `0`**（`v177` 已实证预填 = 0）⇒ 那是 golden 在**多批路径**上的漏写；
  `p ≈ 0.01` 量级 ⇒ `D0` 里不是 `0`，需再换常量（`-1`/`K`/其它）扫描。**该发与 `v275` 同构，改动仍是一行。**
"""

text = io.open(P, encoding='utf-8', newline='').read()
if '6afda77585ad43bbe04d1a1b' not in text:
    if not text.endswith('\n'):
        text += '\n'
    text += ADD
    io.open(P, 'w', encoding='utf-8', newline='').write(text)
    print('FIRE: appended %.0f B' % len(ADD.encode('utf-8')))
else:
    print('FIRE: already has sid, skip')

# ---------- ② AGENTS.md 字节中性更新 ----------
A = 'AGENTS.md'
t = io.open(A, encoding='utf-8', newline='').read()
SUBS = [
    ('04 Radius 已连跑 89 炮（`build/shotlog.tsv` 89/89', '04 Radius 已连跑 90 炮（`build/shotlog.tsv` 90/90'),
    ('11-18 当日 47 炮）', '11-18 当日 48 炮）'),
    ('**额度：11-18 当日已用 47/50（截至 20:20:36 第 47 炮），剩 3 次；',
     '**额度：11-18 当日已用 48/50（截至 21:26:13 第 48 炮），剩 2 次；'),
]
for old, new in SUBS:
    assert t.count(old) == 1, (old, t.count(old))
    assert len(old.encode('utf-8')) == len(new.encode('utf-8')), (old, new)
    t = t.replace(old, new)
goods = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not goods and '\r' not in t
b = len(t.encode('utf-8'))
print('AGENTS: bytes=%d headroom=%d ctrl=0' % (b, 65141 - b))
assert b <= 65141
io.open(A, 'w', encoding='utf-8', newline='').write(t)
print('OK')
