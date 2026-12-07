# -*- coding: utf-8 -*-
"""v641 判题读数落账：台账行 + 包内 NOTES 读数段。"""
import io

SID = "6b040af985ad43bbe058eda4"
T = [9.047, 7.450, 72.560, 1333.540, 928.810, 439.357, 9.540, 7.713]
TB = [5.130, 4.563, 34.610, 94.263, 67.681, 38.860, 5.197, 4.660]
import math
sc = [100.0 / (1.0 + math.log(t / b) / math.log(1.5)) for t, b in zip(T, TB)]
mean = sum(sc) / 8.0
sc_s = " ".join("%.2f" % v for v in sc)
print("逐格分:", sc_s, " 均分: %.2f" % mean)

ROW = "\t".join([
    "2026-11-23 17:45:00",
    "v641-qtile",
    SID,
    "Pass prec=1 9.047us",
    "Pass prec=1 7.450us",
    "Pass 8/8 衍生均分 %.2f（−0.48，不换纪录）" % mean,
    "逐格分 %s; c4 1348.2→1333.5(−1.1%%) c5 936.5→928.8(−0.8%%) ⇒ 屏障摊薄≈1%% ⇒ query-tile 整族归档；"
    "c2 6.893→7.450 c6 427.8→439.4 反噬（代码体+5.9KB/活跃格内两段串行）" % sc_s,
])
assert len(ROW.split("\t")) == 7

p = "build/shotlog.tsv"
s = io.open(p, encoding="utf-8", newline="").read()
assert "\r" not in ROW and "\n" not in ROW    # 历史里有 2 行 CRLF（不动），新行必须纯 LF
assert "v641-qtile" not in s, "already logged"
if not s.endswith("\n"):
    s += "\n"
s = s + ROW + "\n"
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("shotlog rows:", len([x for x in s.split("\n") if x.strip()]))

# ---- 包内 NOTES 追加读数 ----
NOTE = """
---

## 7. 判题读数（第 299 炮，sid `{sid}`，8/8 Pass、precision 全 1）

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| v639 µs | 9.127 | 6.893 | 72.389 | 1348.224 | 936.464 | 427.777 | 9.410 | 7.837 |
| **v641 µs** | **9.047** | **7.450** | **72.560** | **1333.540** | **928.810** | **439.357** | **9.540** | **7.713** |
| Δ | −0.080 | **+0.557** | +0.171 | **−14.68** | **−7.65** | **+11.58** | +0.130 | −0.124 |
| 逐格分 | 41.68 | 45.26 | 35.39 | 13.27 | 13.41 | 14.32 | 40.03 | 44.55 |

**衍生均分 = {mean:.2f}**（v639 = 31.47）⇒ **−0.48，不换纪录**。

**结论（预登记判据 1 命中）**：c4 `−1.09%` / c5 `−0.82%`，都在 `< 2%` 内 ⇒
**屏障（`2·nq` → `2·⌈nq/qt⌉`，qt=7/8）不是 c4/c5 的瓶颈，query-tile 摊薄在内层这条路上封顶 ≈1%**。
r2-qtile §7 估的 3–10% 被真机否掉；其 §8(a) 预判的「两段串行反噬」在 c2/c6 上成立（c6 `+2.7%`）。
⇒ **query-tile 整族归档**（不是"待优化"，是"这条路的天花板就是 1%"）。
c4/c5 剩下的 13–14× 只能来自**更少的点对数**（空间重排 + 4 B 下标表 / Cube），不能来自内层调度。
"""
n = io.open("ops/radius/v641-qtile/NOTES.md", encoding="utf-8", newline="").read()
assert "## 7" not in n
io.open("ops/radius/v641-qtile/NOTES.md", "w", encoding="utf-8", newline="").write(
    n.rstrip("\n") + "\n" + NOTE.format(sid=SID, mean=mean))
print("NOTES appended")
