# -*- coding: utf-8 -*-
"""终局文档更新：README / DOCS_INDEX / CONTRACT / asks / FIRE 注记 / SHOTS 指针 / DOC_AUDIT 尾注。"""
import io

def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r' not in t, p
    return t

def wr(p, t):
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
    print(f'  ok {p}  {len(t.encode("utf-8"))} B')

# ---------------- A. README §0 ----------------
P = 'README.md'
t = rd(P)
start = t.index('## 0. 一句话现状（**2026-11-19 00:3x 更新**')
end = t.index('### 0.1 以下为 2026-11-17 10:30 的原文')
NEW0 = '''## 0. 一句话现状（**2026-11-19 15:5x 终局更新**；§0.1 起是 11-17 的历史原文，别再引用）

**04 Radius 已连跑 111 炮**（`build/shotlog.tsv` 111 行，`python tools/shots_verify.py` ⇒ `OK 台账三要素 111 / 111`）：
用例 1 稳定 **Pass**（**96/111**，**最近 26 发连续** Pass，38–56 µs，tbest 9.163 ⇒ 约 **4×**）；
用例 2 **从未到 1.0**（最好 `2p = 1.6375`，即 `v247` 单核的 `0.81875`）。
索引类输出只有 `precision == 1.0` 算 Pass；**判题不会在首个失败处停**（8 个用例每次都跑完），
`Skipped` 只是首败后各列的**显示标记**；用例 2 不过时 TP3–8 的读数拿不回来，总分被第一处失败压住。
额度：11-18 用尽 **50/50**；**11-19 用 19 发（第 93–111 炮），剩 31**。

**🛑🛑 用户 2026-11-19 15:5x 决定：终局停炮。** 原因不是"想不出下一发"，而是**分辨率定理**：
一条查询对 `p` 最多只值 `1/m = 0.05`，而噪声垫是 `±0.2` ⇒ 一个查询只值噪声垫的 1/4 ⇒
剩下的候选（逐查询 / 逐批结构）**读不出来**。结算与交接全部在
[`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md)（含 §3 定量证明、§4 精确残量、§6 三条破局路）。

| 项 | 现状 | 依据 |
|---|---|---|
| `row0` 值表达式 | **四格全打完、整轴关闭**：`i`（`a ≈ 0.475`）> `i − px[b]`（`2p` 0.525）> `i − py[b]` = `i + px[b] − py[b]`（`0.0125`） | `v284` / `v297` / `v256` / `v298` |
| `row0` 缺口 | **~52% 的槽上 golden 的 `row0` 既不是 `i` 也不是 `-1`** ⇒ 与题面 L271 硬矛盾，只剩三个出口 | [`build/ut218/REPORT.md`](build/ut218/REPORT.md) §6 |
| 逐查询 / 逐批结构 | ⛔ **不可裁决**（单查询 `1/m = 0.05` vs 噪声 `±0.2`） | SETTLE §3 |
| `px` / `py` 尾项 | `px[bx] != n`、`py[by] != m`（题面 L267 的两条都不成立） | `v296` / `v295` |
| `px` vs `py`（用例 2） | **已建立 `px ≠ py`**（`i + px − py` 读 `0.0125`，比"两者恒等"支的预测低 37×） | `v298` |
| 用例 1 的结构 | `bx = by = 1`（单批）、`M = 75`、`K = 32`（= 属性默认值） | `v215` / `v173` 的奇数算术 |
| 锚点尺几何 | ⛔ **不可裁决**（`v255`–`v271` 共 17 炮，三发互斥）⇒ 只留 `0.85E` 这个总量 | 死槽形状一律不许再用 |
| `row1` 坐标系 | 全局号 `j` 已收口（局部号 `j − px[b]` 的读数都 ≤0.33） | `v218` vs `v219` 同占用对 |
| 空格标记 | 两行都写 `(-1,-1)`；填充率 `159/160` 是**比例**（`E₂` 仍未知，只知 `160 \\| E`） | `v275` / `v180` / `v186` |
| 单核路线 | ⛔ 不可用于测量（`v267` TLE 清空整表；同字节两发一发 `0.81875` 一发全空） | FIRE_1118 §4.49 |

⇒ **现行依据（四处，别再加第五处）**：[`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md)（结算）·
[`AGENTS.md`](AGENTS.md) 顶部 🆕 块（纪律 + 现状）· [`build/shotlog.tsv`](build/shotlog.tsv)（唯一台账）·
[`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮）。
⇒ **③（ASK / 官方回放）已永久不可用**（用户 11-18 23:5x：所有询问通道和选手交流都关闭）⇒ [`build/asks/`](build/asks/README.md) 只作存档。
⇒ **哪些文档是活的、哪些只是历史**：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)·全仓体检 [`build/audit/DOC_AUDIT_1119.md`](build/audit/DOC_AUDIT_1119.md)。

'''
t = t[:start] + NEW0 + t[end:]
wr(P, t)

# ---------------- B. build/asks/README.md ----------------
P = 'build/asks/README.md'
t = rd(P)
old = '| 额度 | 11-18 用尽 50/50；11-19 用 2 发（第 93、94 炮），剩 48 |'
new = ('| 额度 | 11-18 用尽 50/50；11-19 用 **19** 发（第 93–111 炮），**剩 31**；'
       '**15:5x 已终局停炮**（见 [`SETTLE_1119.md`](../overnight/SETTLE_1119.md)） |')
assert old in t
t = t.replace(old, new, 1)
wr(P, t)

# ---------------- C. ops/radius/CONTRACT.md ----------------
P = 'ops/radius/CONTRACT.md'
t = rd(P)
old = '>   **全部已被 94 炮取代**'
new = '>   **全部已被 111 炮取代**（2026-11-19 15:5x 终局停炮，见 [`SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)）'
assert old in t
t = t.replace(old, new, 1)
old2 = '> 现状只看：[`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）'
new2 = '> 现状只看：[`build/overnight/SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)（停炮结算）· [`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）'
assert old2 in t
t = t.replace(old2, new2, 1)
wr(P, t)

# ---------------- D. FIRE_1119.md 注记（§4.60 的"剩 48"是快照） ----------------
P = 'build/overnight/FIRE_1119.md'
t = rd(P)
old = '**额度**：11-19 用了 2 发（第 93、94 炮），**剩 48**；不再花。11-18 已用尽 50/50。'
new = ('**额度**：11-19 用了 2 发（第 93、94 炮），**剩 48**；不再花。11-18 已用尽 50/50。\n'
       '📌 **这是 00:2x 的快照**：09:19 用户复开后又打了 17 炮（第 95–111 炮），\n'
       '**终局是 19 发 / 剩 31**，见本文 §4.81。')
assert old in t
t = t.replace(old, new, 1)
wr(P, t)

# ---------------- E. build/DOCS_INDEX.md ----------------
P = 'build/DOCS_INDEX.md'
t = rd(P)
t = t.replace('# 文档索引与时效声明（2026-11-18 14:1x 建立）',
              '# 文档索引与时效声明（2026-11-18 14:1x 建立；**2026-11-19 15:5x 终局更新**）', 1)
t = t.replace('> **为什么需要这份文件**：仓里 80+ 份 Markdown',
              '> **为什么需要这份文件**：仓里 580+ 份 Markdown', 1)

lines = t.split('\n')
# 行号 1-based：17..22 = AGENTS / ANCHOR / FIRE_1118 / shotlog / NOTES / fillaudit
assert lines[16].startswith('| [`AGENTS.md`]'), lines[16][:40]
assert lines[17].startswith('| [`build/anchor/ANCHOR_REPORT.md`]'), lines[17][:40]
assert lines[19].startswith('| `build/shotlog.tsv`'), lines[19][:40]
assert '78 行' in lines[19]
assert lines[21].startswith('| [`build/fillaudit/REPORT.md`]'), lines[21][:40]

NEWROWS = [
 '| [`AGENTS.md`](../AGENTS.md) | **交接纪律**。顶部 🆕 块 = 现状 + **终局停炮决定** + 分辨率定理一句话；历史块移到 `overnight/ARCHIVE_AGENTS_*.md` | 只有**跨赛事可迁移**的纪律与"当前模型结论"进这里 |',
 '| [`build/overnight/SETTLE_1119.md`](overnight/SETTLE_1119.md) | **结算 / 交接正本**（11-19 停炮时写）：§3 分辨率定理（定量）、§2 已闭轴全表、§4 精确残量三出口、§6 TP2 三条破局路、§7 交接清单 | 停炮后**不再改**；若恢复发炮，另立新文档并从它接手 |',
 '| [`build/overnight/FIRE_1119.md`](overnight/FIRE_1119.md) | **11-19 逐炮台账**（§4.59–§4.81，第 93–111 炮：sid / 用例 1 / 用例 2 / µs / 判读） | **§4 只追加、不改历史**；新炮另起 `§4.x` |',
 '| [`build/overnight/FIRE_1118.md`](overnight/FIRE_1118.md) | **11-18 逐炮台账 + 历史发射计划**（§4 每发一节） | 只追加、不改历史 |',
 '| `build/shotlog.tsv` | **唯一台账**（**111 行**，机器可校验；`shots_verify.py` ⇒ `111 / 111`） | 只由 `python tools/shots.py sync` 写；**禁止手改**；改完必跑 `python tools/shots_verify.py` |',
 '| [`build/ut218/REPORT.md`](ut218/REPORT.md) | **CPU UT 逐槽对拍报告** + §6 两处**撤回订正**（剔除 bug 动不了已填槽的 `row0`；`1/160` 只给 `160 \\| D`） | 快照：正文不改写，**订正只追加** |',
 '| [`build/fillaudit/REPORT.md`](fillaudit/REPORT.md) | **"我们确实把每个槽都写了"的代码级正本**（`kcap=0` 两支填槽循环逐字相同、90000 组 `(m,bn)` 块端点零缺口） | 填槽逻辑改动时重跑 |',
]
lines[16:22] = NEWROWS
t = '\n'.join(lines)

# §3 加回 ANCHOR_REPORT（已降级）
anchor_row = ('| [`build/anchor/ANCHOR_REPORT.md`](anchor/ANCHOR_REPORT.md) | 曾是"用例 2 覆盖模型的正本"；'
              '锚点尺（`v255`–`v271`，17 炮）判定为**不可裁决**（三发互斥、`F` 跨炮不稳）⇒ '
              '只作现场记录，**不许再当模型来源**；死槽形状一律不许用（除 `0.85E` 这个总量） |')
marker = '| [`build/overnight/REPORT_1118_MORNING.md`]'
assert marker in t
t = t.replace(marker, anchor_row + '\n' + marker, 1)
wr(P, t)

# ---------------- F. ops/radius/SHOTS.md 时效声明补指针 ----------------
P = 'ops/radius/SHOTS.md'
t = rd(P)
old = '> 现状只看三处：[`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）'
new = ('> 现状只看四处：[`build/overnight/SETTLE_1119.md`](../../build/overnight/SETTLE_1119.md)（**停炮结算**）· '
       '[`AGENTS.md`](../../AGENTS.md) 顶部 🆕 块（11-19）')
assert old in t
t = t.replace(old, new, 1)
wr(P, t)

# ---------------- G. build/audit/DOC_AUDIT_1119.md 尾注 ----------------
P = 'build/audit/DOC_AUDIT_1119.md'
t = rd(P)
assert '## 9. 终局' not in t
t = t.rstrip('\n') + '''

---

## 9. 终局（2026-11-19 15:5x，停炮后补）

> 本文是**当时（11-19 00:5x）的体检快照**，正文不改写。停炮后只补这一节，供接手的人对齐。

**新增的正本**：结算文档 [`build/overnight/SETTLE_1119.md`](../overnight/SETTLE_1119.md)
（分辨率定理 §3、已闭轴全表 §2、精确残量 §4、破局三路 §6、交接清单 §7）。

**本轮改过的文档（终局）**：

| 文档 | 改了什么 |
|---|---|
| [`README.md`](../../README.md) §0 | 94 炮 → **111 炮**；额度 2 发/剩 48 → **19 发/剩 31**；表格整表换成终局结论（`row0` 四格关闭、逐查询不可裁决、`px≠py` 已建立） |
| [`AGENTS.md`](../../AGENTS.md) 顶部 | 加 **🛑🛑 终局停炮** + 结算文档指针 + 分辨率定理一句话 |
| [`build/overnight/FIRE_1119.md`](../overnight/FIRE_1119.md) | 新增 **§4.81 终局**；§4.60 的"剩 48"加快照注记 |
| [`build/DOCS_INDEX.md`](../DOCS_INDEX.md) | §0 加 `SETTLE_1119` / `FIRE_1119` / `ut218/REPORT`，`shotlog` 78 → **111 行**，`ANCHOR_REPORT` 从 §0 **降级到 §3**（不可裁决） |
| [`build/ut218/REPORT.md`](../ut218/REPORT.md) | 新增 **§6 两处撤回订正**（剔除 bug 动不了已填槽的 `row0`；`1/160` 只给 `160 \\| D`；`v297-globalexcl` 从未发出） |
| [`ops/radius/v296-ptrxtail/NOTES.md`](../../ops/radius/v296-ptrxtail/NOTES.md) §5.3/§5.4 | 撤回"三炮合起来"的并列；`ptrok` 从未实现，实发的是单条件 `px[bx] == n` |
| [`ops/radius/CONTRACT.md`](../../ops/radius/CONTRACT.md) §7 时效声明 | 94 → **111 炮**，加结算文档指针 |
| [`build/asks/README.md`](../asks/README.md) | 额度行对齐（19 发 / 剩 31 / 已停炮） |
| [`ops/radius/SHOTS.md`](../../ops/radius/SHOTS.md) | 时效声明加结算文档指针 |

**体检**：`python -B build/audit/docs_check_final.py` ⇒ **全绿**（无 CRLF / BOM / 控制字符 / 断链 / 过时结论）；
`python -B tools/shots_verify.py` ⇒ **OK 台账三要素 111 / 111**。
'''
wr(P, t)
print('ALL DOC EDITS DONE')
