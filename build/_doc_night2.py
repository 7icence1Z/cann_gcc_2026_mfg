# -*- coding: utf-8 -*-
import io

P = "build/research/night/NEXT_DAY.md"
ADD = u"""

## 7. 04:31 误发换来的一条形状事实：**c4 是「少查询 × 多块」，不是「多查询 × 少块」**

`v528-nodup`（= `v526.sure` + `v528.nodup`，两半未分离）**误发**（脚本 bug，见 §8）并读回
**8/8 Pass、衍生均分 22.89**（v520 同刻 22.60）。逐格对 v520：
`c1 +3.02`（噪声）/ `c2 +1.80`（噪声）/ **`c3 -4.43 us = -5.8%`** / **`c4 -10.53 = -0.78%`** /
**`c5 -6.95 = -0.74%`** / **`c6 -3.20 = -0.70%`** / `c7 -1.02`（噪声）/ `c8 -2.04`（噪声）。
c4 的单发噪声是 ±0.02% ⇒ **-0.78% 是硬读数**。

`RadiusGridScan` 的块壳（`Duplicate x3` + `Gather x3`）是**每块一次**、被本核查询数 `nq` 除。
我原来按 `nq ≈ 1248`（由 `m·K ≈ 3.19e6`、`K=64` 反解）估 0.03%，实测 0.78% ⇒

> **`nq(c4) ≈ 0.375 / 0.0078 ≈ 48`，即 c4 只有几十条查询/核。**

⇒ **c4 的成本结构 = 少数查询 × 每条查询扫过整个定义域的全部块**（再叠每（块,查询）的数学 + 取值）。
这与它 12.83x 的差距自洽：**我们把全定义域对每条查询扫了一遍**。
⇒ 后果：c4 往上走只剩两条路 —— (1) **少扫块**（索引/排序，因判题点云随机序已封）；
(2) 每次块扫更便宜（向量密度已贴 roofline，`NB` 轴已封）。**块壳优化最多值 0.78%，别再往那里投。**

## 8. 一条运维事故（必须记住，会静默丢额度）

**`build/_fireNNN.ps1` 里不许写中文注释。** `v528` 的装填脚本注释行尾全角右括号被写坏成乱码，
**吞掉了换行**，`$target = Get-Date "..."` 掉进注释 ⇒ `$target = $null` ⇒ `while ((Get-Date) -lt $null)` 恒 false
⇒ **装填后 2 秒就发**（04:31:07，比计划早 77 min）。修法（已用在 `_fire529.ps1`）：
ASCII-only 注释 + `[datetime]::ParseExact(...)` + `if ($target -eq $null -or $target.Year -ne 2026) { throw }`。
判据：装填后**立刻**看一眼 `build/shots_pending.tsv` 有没有新行 —— 有就是早发。
"""

s = io.open(P, encoding="utf-8").read()
assert u"## 7. 04:31" not in s
io.open(P, "w", encoding="utf-8", newline="\n").write(s.rstrip() + ADD)
print("ok", len(s), "->", len(s.rstrip() + ADD))
