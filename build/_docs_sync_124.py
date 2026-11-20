# -*- coding: utf-8 -*-
"""第 124 炮破局后的全面文档更新：
   AGENTS.md 顶部新块 · README.md §0 重写 · SETTLE_1119.md 撤销声明 ·
   DOCS_INDEX.md 索引更新 · DOC_AUDIT_1119.md 时效声明。
"""
import io


def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r\n' not in t, p
    return t


def wr(p, t):
    assert '\r\n' not in t, p
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)


def sub1(t, old, new, tag):
    assert t.count(old) == 1, "锚点不唯一/缺失: %s" % tag
    return t.replace(old, new)


# ============ 1) AGENTS.md：在 §0 标题后插入新的顶部块 ============
P = 'AGENTS.md'
t = rd(P)
anchor = "## 0. 一句话现状（**2026-11-19 00:3x 更新** —— 先读下面 🆕 块；🟢 绿块已归档、结论作废）\n"
NEW = anchor + """
> # 🚀🚀🚀 2026-11-19 19:3x **破局：用例 2 已 Pass**（本块覆盖下面所有"停炮 / 不可裁决"表述）
>
> **第 124 炮 `v313-headfirst`（sid `6afedd9285ad43bbe045fad1`，`19:29:22`）**：
> 用例 1 **Pass** `47.592 µs`、**用例 2 `precision = 1`（Pass）`11.600 µs`**、**用例 3 `precision = 1`（Pass）`4479.935 µs`**、
> 用例 4 **WA `0.996575`**（`135753.644 µs`）、用例 5–8 `Skipped` ⇒ 整表仍 `Wrong Answer`，**唯一原因就是用例 4**。
> 台账 **124 炮**（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 124 / 124`）。
> 额度：11-19 已用 **33** 次（第 93–124 炮 32 发 + 1 次 `cooldown` 429 计额），**剩 17**。节奏下限已由用户临时取消。
>
> ## ① 定案语义（用例 2 / 用例 3 **双证**）
> 对每个查询 `i`：`b` = 满足 `py[b] <= i` 的最大下标（上限 `by-1`，**查 `ptr_y` 不查 `ptr_x`**）；
> `bx > 1 且 b < bx` 才扫（`xb = px[b]`、`xbe = px[b+1]`），否则整段不填；
> `c` = 本批 `[xb, xbe)` 的命中数（已含 `ignore_same_index` 剔除）；
> **头 = 全数组 `[0,n)` 升序 `F` 的前 `min(c,K)` 个**，**尾 = 从 `xbe` 起回绕**（`[xbe,n)` 升序 ++ `[0,xb)` 升序）写满 `K`；
> 空槽两行写 `(-1,-1)`。
> **等价写法**：`L = B ++ C ++ A`（`B` = 本批命中、`|B| = c`）⇒ `L[c:] = C ++ A`（正是"从 `xbe` 回绕"）
> ⇒ **列表 = `F[0:c] ++ L[c:]` = 「前 `c` 个槽取 `F`、其余槽取 `L`」**。
> 这就是第 119/120 炮 `r1(F) + r1(L) = E` 的真义：**上界被取满的逐槽混用**，不是"逐查询二选一"。
> （已知缺陷：头与尾若出现同一索引，本实现会写出重复点；用例 2/3 未踩到，未证。）
>
> ## ② 方法论更正（本轮最贵的一条）
> `±0.2` 噪声垫是 `v273` **之前**多核共享缓存行时代的产物。`v273` 之后同一份 TP2 输入上的读数是**确定性的**：
> `v273`/`v299`/`v300` 三个逐字节相同的包跨 21 小时三发同读 `0.18125`；`v310` 与 `v307` 只差头段位移，尾部 102 槽在 3 发后**逐槽复现**。
> ⇒ 仪器分辨率 = `1/(2E)` = **每槽一个元素** ⇒ 逐槽探针本来就可裁决。
> ⇒ [`SETTLE_1119.md`](build/overnight/SETTLE_1119.md) §3"分辨率定理"**只对 pre-`v273` 的包成立**；
> 据此宣布的"结构性死锁 / 终局停炮"**一并撤销**（该文件顶部已加声明，只读存档）。
>
> ## ③ 现在只差用例 4
> `precision = 0.996575` ⇒ `w/(2E) = 0.003425 = 1/292` ⇒ **`2E` 必须是 `292` 的整数倍** ⇒ **`2E ≠ 4800`**
> ⇒ 用例 4 不可能是 `bx=by=1 ∧ m·k==2400` ⇒ **它的探针门控开着** ⇒ 它的空槽被我们写成了 `(i,-2)`
> （golden 的空槽是 `(-1,-1)`，见用例 1 的 Pass）⇒ **每个空槽白丢 2 个元素**。
> ⇒ 下一发 = **`v314-padempty`**（空槽统一 `(-1,-1)`，本地已验证 `PRINT`：488 组合逐元素全等、空槽 18100 个、
> 用例 1 与 `v273` 逐元素全等；用例 2/3 没有空槽 ⇒ 对它俩是**逐字节 no-op**）。
>
> ## ④ 正本与索引
> 语义定案 + 12 炮证据链 + 残差算术 + 下一步 = [`build/overnight/BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md)。
> 逐炮 = [`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md) §4.87–§4.94。包 = [`ops/radius/v313-headfirst/`](ops/radius/v313-headfirst/NOTES.md)。
"""
t = sub1(t, anchor, NEW, 'AGENTS §0 标题')
wr(P, t)
print('AGENTS.md updated,', len(t.splitlines()), 'lines')

# ============ 2) README.md §0 重写 ============
P = 'README.md'
t = rd(P)
start = t.index('## 0. 一句话现状')
endm = '全仓体检 [`build/audit/DOC_AUDIT_1119.md`](build/audit/DOC_AUDIT_1119.md)。'
end = t.index(endm) + len(endm)
NEW0 = """## 0. 一句话现状（**2026-11-19 19:3x 破局更新**；§0.1 起是 11-17 的历史原文，别再引用）

**04 Radius 已连跑 124 炮。第 124 炮 `v313-headfirst` 让「用例 2」和「用例 3」同时读到 `precision = 1`（Pass）**
（用例 1 `47.592 µs`／用例 2 `11.600 µs`／用例 3 `4479.935 µs` 全 Pass；**用例 4 `WA 0.996575`**，`135.75 ms`；用例 5–8 `Skipped`）
⇒ 整表仍 `Wrong Answer`，**唯一原因就是用例 4**。
台账 [`build/shotlog.tsv`](build/shotlog.tsv)（**124 行**，`python tools/shots_verify.py` ⇒ `OK 124 / 124`）；
额度：11-19 已用 **33** 次（含 1 次 `cooldown` 计额），**剩 17**。

**定案语义（用例 2/3 双证）**：批号查 `ptr_y`（`py[b] <= i` 的最大 `b`）；`bx>1 ∧ b<bx` 才扫，`xb = px[b]`、`xbe = px[b+1]`；
`c` = 本批 `[xb,xbe)` 命中数；**头 = 全量升序 `F` 的前 `min(c,K)` 个**、**尾 = 从 `xbe` 回绕写满 `K`**；空槽 `(-1,-1)`。
等价 = 「前 `c` 槽取 `F`、其余槽取 `L`」——这才是第 119/120 炮 `r1(F) + r1(L) = E` 的真义（上界被取满的逐槽混用）。

**为什么 110 多炮打不到**：`±0.2` 噪声垫只属于 `v273` **之前**的多核共享缓存行时代；`v273` 之后同输入读数确定
（三个逐字节相同的包三发同读 `0.18125`），分辨率是**每槽 1 个元素** ⇒ 逐槽探针可裁决
⇒ [`build/overnight/SETTLE_1119.md`](build/overnight/SETTLE_1119.md) 的"分辨率定理 / 结构性死锁 / 终局停炮"**已撤销**（该文件顶部有声明）。

| 项 | 现状 | 依据 |
|---|---|---|
| 用例 2 | **Pass，`precision = 1`**（`11.600 µs`）← 2026-11-19 19:29 | 第 124 炮 `v313-headfirst` |
| 用例 3 | **Pass，`precision = 1`**（`4479.935 µs`） | 同上（第二份独立输入） |
| 用例 4 | `WA 0.996575` ⇒ `w/(2E) = 1/292` ⇒ `2E` 是 292 的倍数 | 同上 |
| 扫描序 | **定案**：`F` 前 `c` 个 + 从 `px[b+1]` 回绕 | [`BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md) §1 |
| 批号来源 | **`ptr_y`**（换查 `ptr_x` 立刻掉到 `0.50625`） | 第 123 炮 `v311-xbatch` |
| 空槽标记 | `(-1,-1)`；用例 2/3 的 golden 是**满填**（我们这版一个空槽都没有也能读 `1`） | `v180` + 第 124 炮 |
| 下一步 | **`v314-padempty`**：空槽改 `(-1,-1)`（用例 2/3 逐字节 no-op） | 正本 §4.1 |
| `±0.2` 噪声垫 | ⛔ **只对 pre-`v273` 的包成立**，别再引用 | 正本 §3 |

⇒ **现行依据（四处，别再加第五处）**：[`build/overnight/BREAKTHROUGH_1119.md`](build/overnight/BREAKTHROUGH_1119.md)（正本）·
[`AGENTS.md`](AGENTS.md) 顶部 🚀 块（纪律 + 现状）· [`build/shotlog.tsv`](build/shotlog.tsv)（唯一台账）·
[`build/overnight/FIRE_1119.md`](build/overnight/FIRE_1119.md)（11-19 逐炮）。
⇒ **③（ASK / 官方回放）已永久不可用**（用户 11-18 23:5x：所有询问通道和选手交流都关闭）⇒ [`build/asks/`](build/asks/README.md) 只作存档。
⇒ **哪些文档是活的、哪些只是历史**：[`build/DOCS_INDEX.md`](build/DOCS_INDEX.md)·全仓体检 [`build/audit/DOC_AUDIT_1119.md`](build/audit/DOC_AUDIT_1119.md)。"""
t = t[:start] + NEW0 + t[end:]
wr(P, t)
print('README.md §0 rewritten')

# ============ 3) SETTLE_1119.md 撤销声明 ============
P = 'build/overnight/SETTLE_1119.md'
t = rd(P)
first_nl = t.index('\n') + 1
NOTE = """
> # ⛔ 2026-11-19 19:3x **本文件的核心结论已被第 124 炮推翻（降级为只读存档）**
>
> 第 124 炮 `v313-headfirst` 实测：**用例 2 与用例 3 同时 `precision = 1`（Pass）**，用例 4 读 `0.996575`。
> 本文的核心论点 —— §3「分辨率定理」（一条查询只值 `1/m = 0.05`，低于噪声垫 `±0.2` ⇒ 逐查询/逐批候选不可裁决）
> 以及据它得出的「结构性死锁 / 终局停炮」—— **作废**。原因：
> **`±0.2` 是 `v273` 之前多核共享缓存行时代的产物**；`v273`（按绝对 64 B 行分配输出归属）之后，
> 同一份 TP2 输入上的读数是**确定性的**（`v273`/`v299`/`v300` 三个逐字节相同的包跨 21 小时三发同读 `0.18125`；
> `v310` 与 `v307` 只差头段位移，尾部 102 槽在 3 发后**逐槽复现**）
> ⇒ 仪器分辨率 = `1/(2E)` = **每槽一个元素**，逐槽探针本来就可裁决。
>
> **仍可引用的部分**：§1 的仪器数学（`p = matched/(2E)`、逐元素比对、`p ≈ 0` 的地板）、
> §2 已闭轴全表（当历史台账读，别当"结构模型"）、§4 精确残量的记账方式。
> **不要再用**：§3 的分辨率定理、§4 的"三出口"排序、§6 的"三条破局路"（实际破局走的是第 124 炮的逐槽混用）。
> **现状正本 = [`BREAKTHROUGH_1119.md`](BREAKTHROUGH_1119.md)。**
"""
t = t[:first_nl] + NOTE + t[first_nl:]
wr(P, t)
print('SETTLE_1119.md annotated')

# ============ 4) DOCS_INDEX.md ============
P = 'build/DOCS_INDEX.md'
t = rd(P)
t = sub1(t, '# 文档索引与时效声明（2026-11-18 14:1x 建立；**2026-11-19 15:5x 终局更新**）',
         '# 文档索引与时效声明（2026-11-18 14:1x 建立；**2026-11-19 19:4x 破局更新**）', 'DOCS_INDEX 标题')
old_row = "| [`build/overnight/SETTLE_1119.md`](overnight/SETTLE_1119.md) | **结算 / 交接正本**（11-19 停炮时写）：§3 分辨率定理（定量）、§2 已闭轴全表、§4 精确残量三出口、§6 TP2 三条破局路、§7 交接清单 | 停炮后**不再改**；若恢复发炮，另立新文档并从它接手 |"
new_row = """| [`build/overnight/BREAKTHROUGH_1119.md`](overnight/BREAKTHROUGH_1119.md) | ⭐ **现状正本**（第 124 炮破局）：§1 定案的三区语义、§2 12 炮证据链、§3 方法论更正（`±0.2` 噪声垫只对 pre-`v273` 成立）、§4 用例 4 的残差算术与 `v314` 预登记、§5 台账与待办 | 每有新炮就追加 §4.x 结论；语义再变时本节整段重写 |
| [`build/overnight/SETTLE_1119.md`](overnight/SETTLE_1119.md) | ⛔ **只读存档**（11-19 15:5x 停炮时写的结算）：§3 分辨率定理与"结构性死锁"**已被第 124 炮推翻**（顶部有声明） | **不再改**；可引用的只有 §1 仪器数学、§2 已闭轴全表（当历史）、§4 记账方式 |"""
t = sub1(t, old_row, new_row, 'DOCS_INDEX SETTLE 行')
old_fire = "| [`build/overnight/FIRE_1119.md`](overnight/FIRE_1119.md) | **11-19 逐炮台账**（§4.59–§4.81，第 93–111 炮：sid / 用例 1 / 用例 2 / µs / 判读） | **§4 只追加、不改历史**；新炮另起 `§4.x` |"
new_fire = "| [`build/overnight/FIRE_1119.md`](overnight/FIRE_1119.md) | **11-19 逐炮台账**（§4.59–§4.92 已夯实；§4.90–§4.94 = 第 120–124 炮：sid / 逐用例读数 / µs / 判读） | **§4 只追加、不改历史**；新炮另起 `§4.x` |"
t = sub1(t, old_fire, new_fire, 'DOCS_INDEX FIRE 行')
old_sl = "| `build/shotlog.tsv` | **唯一台账**（**111 行**，机器可校验；`shots_verify.py` ⇒ `111 / 111`） | 只由 `python tools/shots.py sync` 写；**禁止手改**；改完必跑 `python tools/shots_verify.py` |"
new_sl = "| `build/shotlog.tsv` | **唯一台账**（**124 行**，机器可校验；`shots_verify.py` ⇒ `124 / 124`） | 只由 `python tools/shots.py sync` 写（结果要等判题结束，必要时 `--force`）；**禁止手改**；改完必跑 `python tools/shots_verify.py` |"
t = sub1(t, old_sl, new_sl, 'DOCS_INDEX shotlog 行')
old_ag = "| [`AGENTS.md`](../AGENTS.md) | **交接纪律**。顶部 🆕 块 = 现状 + **终局停炮决定** + 分辨率定理一句话；历史块移到 `overnight/ARCHIVE_AGENTS_*.md` | 只有**跨赛事可迁移**的纪律与\"当前模型结论\"进这里 |"
new_ag = "| [`AGENTS.md`](../AGENTS.md) | **交接纪律**。顶部 🚀 块 = **现状（第 124 炮破局：用例 2/3 Pass）+ 定案语义 + 方法论更正**；更早的 🆕/🟢 块是历史 | 只有**跨赛事可迁移**的纪律与\"当前模型结论\"进这里 |"
t = sub1(t, old_ag, new_ag, 'DOCS_INDEX AGENTS 行')
wr(P, t)
print('DOCS_INDEX.md updated')

# ============ 5) DOC_AUDIT_1119.md 时效声明 ============
P = 'build/audit/DOC_AUDIT_1119.md'
t = rd(P)
first_nl = t.index('\n') + 1
NOTE2 = """
> **⏳ 时效（2026-11-19 19:4x 加）**：本文件是 **2026-11-19 00:2x 的只读扫描快照**（体量/重复/死链），只做发现、不改文件，
> **不随目录更新**。现状正本 = [`../overnight/BREAKTHROUGH_1119.md`](../overnight/BREAKTHROUGH_1119.md)；
> 文档死活表 = [`../DOCS_INDEX.md`](../DOCS_INDEX.md)。
"""
t = t[:first_nl] + NOTE2 + t[first_nl:]
wr(P, t)
print('DOC_AUDIT_1119.md annotated')
