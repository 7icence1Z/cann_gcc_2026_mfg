# -*- coding: utf-8 -*-
"""README.md §0 换到 v648 现状；11-19 那张表折进 <details> 标为「已作废」。"""
import io

R = "README.md"
s = io.open(R, encoding="utf-8", newline="").read()
n0 = len(s)

OLD_HEAD = "## 0. 现状（2026-11-19 22:30：**8/8 全 Pass**）\n\n| 用例 | 状态 |"
assert s.count(OLD_HEAD) == 1, s.count(OLD_HEAD)

NEW_HEAD = """## 0. 现状（**2026-11-23 21:1x**；唯一权威 = [`AGENTS.md`](AGENTS.md) §0）

**纪录 = 第 306 炮 `v648-finegate`**：sid `6b042bc885ad43bbe0b07c51`（11-23 20:04:23），**8/8 全 Pass、precision 全 1**，
内核 md5 `3C07DBB271F83C47E8C01EF950782F44`，**衍生均分 32.61**，**榜第 8**（#7 `33.33` ⇒ 差 **+0.72**）。
唯一变量：段门压实的段宽 **64 → 32 lane**（净 **−27 B**）。台账 **316 炮**（`python tools\\shots_verify.py` ⇒ `OK 台账三要素: 316 / 316`）。

| 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| µs（**v648 纪录**） | **8.670** | **6.680** | **67.969** | 1301.435 | 905.759 | 413.536 | **9.107** | **7.690** |
| 官方 `tbest` µs | 5.130 | 4.563 | 34.610 | 94.263 | 67.681 | 38.860 | 5.197 | 4.660 |
| 倍数 | 1.69× | 1.46× | 1.96× | **13.81×** | **13.38×** | **10.64×** | 1.75× | 1.65× |
| 逐格分 | 43.58 | 51.54 | 37.53 | **13.38** | **13.52** | **14.64** | 41.96 | 44.72 |

- **钱全在 ms 三格**（c4/c5/c6 的逐格分只有 13~15，四格 µs 已在结构地板 —— 四刀分解见 [`AGENTS.md`](AGENTS.md) §0.1）。
- **今夜唯一被双发复现的真机制**：块宽 `NB` 2048 → 4096，且**必须按形状设门**（`(qs1-qs0)·a.k > 1000`）⇒
  c5 **906 → 800 / 814.7 µs（−11.7% / −10.1%）**；一律 4096 会让 c7 UB 越界、时间 **+885%**（详见 §0.7）。
  其余 11 个方向（铺底、写端、位扫描、阈值、查询块、掩码视图…）全负或落在噪声里 ⇒ **加代码就是税**。
- **额度**：50 发/天，北京 00:00 重置；11-23 已用约 **38** ⇒ 剩约 **12**。平台侧权威计数看 `submit` 的 429 回执。
- **发炮 / 读数**：`python tools\\cannjudge.py submit --problem radius --dir ops\\radius\\<包>` → `query` →
  `python -B build\\_read_shot.py`；台账 [`build/shotlog.tsv`](build/shotlog.tsv)。
- **哪份文档算数**：[`build/overnight/DOC_MAP_1123.md`](build/overnight/DOC_MAP_1123.md)（权威顺序 + 今日作废的说法）。

<details><summary>11-19 22:30 的历史快照（**已作废，只留作演进记录**）</summary>

| 用例 | 状态 |"""

s = s.replace(OLD_HEAD, NEW_HEAD)

# 折进 </details>
OLD_TAIL = """  [`v324-nospin`](ops/radius/v324-nospin/NOTES.md)（拆尺子 ⇒ 真基线）。
"""
assert s.count(OLD_TAIL) == 1
s = s.replace(OLD_TAIL, OLD_TAIL + "\n</details>\n\nThe 11-19 快照里的「下一步」排序已作废：c4/c5 现在各快 **100 倍**，路径判断以\n"
                                   "[`AGENTS.md`](AGENTS.md) §0.2 与 §0.7 为准（ms 三格靠换算法族，常量与补丁级改动已读死）。\n")

# 旧的「下一步 = 性能」段引用的是 134 ms / 106 ms 的老读数，标注作废
OLD_NEXT = "**下一步 = 性能（正确性已收口）**：8/8 全 Pass，8 个用例**每一个都慢于官方 `tbest`**（2.5×–518×）。"
assert s.count(OLD_NEXT) == 1
s = s.replace(OLD_NEXT, "**（作废，仅存档）下一步 = 性能（正确性已收口，2026-11-19 口径）**：8/8 全 Pass，8 个用例**每一个都慢于官方 `tbest`**。")

assert not [c for c in s if ord(c) < 0x20 and c not in "\n\t"]
io.open(R, "w", encoding="utf-8", newline="").write(s)
print("README.md %d → %d B" % (n0, len(s)))
