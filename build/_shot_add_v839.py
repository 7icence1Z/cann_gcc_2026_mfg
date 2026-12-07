# -*- coding: utf-8 -*-
"""11-25 台账 + FACTS 更新（v839 读数 + 账的重算）。"""
import pathlib

ROWS = [
    ("2026-11-25 00:29", "v839-clampbox", "6b05bb6b85ad43bbe0595257",
     "9.327 / 7.483 / 69.729 / 642.779 / 298.435 / 420.336 / 9.563 / 8.097",
     "**8/8 Pass prec 1，衍生 31.87**；`RadiusCellGroup` 的点到盒距离改 clamp 形式"
     "（`m = x - clamp(x,lo,hi)`，DD=2 由 13 条向量算术降到 9 条，逐位等价、屏障道数不变、无别名）。"
     "**c4 −16.3 µs（−2.5%）/ c5 −11.8 µs（−3.8%）**，同窗口 c1/c2/c3 −1% ⇒ 净 c4 ≈ −1.7%、c5 ≈ −3.0%。"
     "⇒ **建候选的向量算术只占 c4 的 ~8%**（8% 的 31% ≈ 2.5% ✓ 自洽）；"
     "「建候选 58%」这个从 nc=40/80 联立解出来的账**错了**，∝nc 的大块（≈385 µs）不是向量算术"),
    ("2026-11-24 23:58", "v835-probe-nostore", "6b05b44085ad43bbe046cee0", "skip", "skip"),
]
# 只追加新行
p = pathlib.Path("build/shotlog.tsv")
text = p.read_text(encoding="utf-8")
if not text.endswith("\n"):
    text += "\n"
for t, pkg, sid, res, note in ROWS:
    if sid in text:
        print("skip", sid)
        continue
    assert res != "skip"
    text += "\t".join([t, pkg, sid, res, note]) + "\n"
    print("added", sid)
p.write_text(text, encoding="utf-8", newline="\n")

BLOCK = """
### 12.10 ★★★ 2026-11-25 00:29 `v839-clampbox` 的判决：**把 c4 的账重算一遍**

改动：`RadiusCellGroup` 的点到盒距离 `m = max(x−hi,0)+min(x−lo,0)` → `m = x − clamp(x,lo,hi)`，
DD=2 每 slab 的向量算术 **13 → 9 条（−31%）**，屏障道数不变、无别名、逐位等价。
读（sid `6b05bb6b85ad43bbe0595257`，8/8 Pass、precision 全 1）：

| | v810 | v839 | Δ |
|---|---|---|---|
| c4 | 659.090 | **642.779** | **−16.3 µs（−2.5%）** |
| c5 | 310.223 | **298.435** | **−11.8 µs（−3.8%）** |
| c1/c2/c3 | 9.273/7.603/72.171 | 9.327/7.483/69.729 | −1%（窗口） |

**推论 1（重要，推翻我 12.9 的 58%）**：`−0.31 × B80 = −16.3 µs` ⇒ **建候选的向量算术 `B80 ≈ 52 µs`，只占 c4 的 8%**。
`audit` 子代理给的 10.6% 是对的；我 12.9 里"建候选 385 µs / 58%"那套账**作废**。

**推论 2（这才是真账）**。把 `nc=40/80` 两条判题读数（`714.664` vs `655.416`）写成
`T(nc) = E·80/nc + G·nc/80 + C`（`G` = 所有 ∝nc 的项，`C` = 常数项）：

```
T(80) = E + G + C = 655.416
T(40) = 2E + 0.5G + C = 714.664
⇒ E − 0.5·G = 59.248          (硬关系，唯一的)
```
一个方程、两个未知数 ⇒ 唯一能用的是边界：`C = 773.5 − 3E ≥ 0 ⇒ E ≤ 258`；`G = 2E − 118.5 ≥ 0 ⇒ E ≥ 59.25`；
再由 `B80 = 52.6 ⊂ G` 得 `E ≥ 85.6`。**E ∈ [86, 258]，而 `G` 的那 385 µs 里只有 52 µs 是向量算术**
⇒ 剩下 ~333 µs 是 `G` 里别的 ∝nc 项，最可能是 **`RadiusCellGroup` 每格重读全部点的 slab DMA**
（nc=80 × 20480 点 × 8 B ≈ 13 MB/发射，L2 命中率高但照样是逐格重放）。
⇒ 「`nc` 是带宽/重放受限，不是算术受限」——这解释了为什么 `nc` 已经最优、为什么 clamp 只值 2.5%。

**待钉死**：`ops/radius/v833-probe-notexact`（`RadiusCellExact` 体直接 `return 1`，+199 B，
md5 `E5749D8568797994D0C52EAC1868570C`）一发读数 `X` ⇒ `E = 659 − X`（扣窗口），
然后 `G = 2(E−59.25)`、`C = 773.5 − 3E` 全部落地。**这是今晚最该发的仪器**。
（`v834-probe-nogroup`，md5 `7DCF173686CE89705A9E548A788A1B61`，是它的下一刀。）

**推论 3（方法学）**：`_suite_cells` **检不出"预筛放宽"**——放宽盒只让候选集变成超集，
复核后输出逐字节不变。我实测过：`Mins(v,v,hi+1e6)` 的破坏版 **8/8 全 PASS**；
换成**收窄**（`Maxs/Mins` 上下界互换）才 **7/8 FAIL**。⇒ 今后 cells 臂的 sabotage 必须**收窄**，不能放宽。
"""

p = pathlib.Path("FACTS.md")
s = p.read_text(encoding="utf-8")
if "12.10" in s:
    print("facts already")
else:
    s = s.rstrip("\n") + "\n" + BLOCK
    p.write_text(s, encoding="utf-8", newline="\n")
    print("facts ok", len(s))
