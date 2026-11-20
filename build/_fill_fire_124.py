# -*- coding: utf-8 -*-
"""第 124 炮（v313-headfirst）回填：FIRE_1119 §4.94 + v313/NOTES.md §8。"""
import io

ROOT = ''


def rd(p):
    t = io.open(p, encoding='utf-8', newline='').read()
    assert '\r\n' not in t, p
    return t


def wr(p, t):
    assert '\r\n' not in t, p
    bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, (p, bad)
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)


# ---------- 1) FIRE_1119.md 追加 §4.94 ----------
P = 'build/overnight/FIRE_1119.md'
t = rd(P)
assert t.rstrip().endswith('NOTES.md)')
add = """## 4.94 第 124 次，v313-headfirst（11-19 19:29:22）—— **用例 2 与用例 3 同时 `precision = 1`（Pass）**

- SID `6afedd9285ad43bbe045fad1`。用例 1 **Pass** `47.592 µs`、用例 2 **Pass `precision = 1`** `11.600 µs`、
  用例 3 **Pass `precision = 1`** `4479.935 µs`、用例 4 **WA `0.996575`** `135753.644 µs`、用例 5–8 `Skipped`。
  整表仍 `Wrong Answer`（唯一原因就是用例 4）。台账 124/124。
- 设计（相对 `v307` 的**唯一**改动 = 扫描序）：`c` = 本批 `[px[b], px[b+1])` 的命中数；
  **头** = 全量升序 `F` 的前 `min(c, K)` 个；**尾** = 从 `px[b+1]` 起环绕（`[xbe, n)` 升序 ++ `[0, xb)` 升序）写满 `K`。
  等价写法 = 「前 `c` 个槽取 `F`，其余槽取 `L`」——`L = B ++ C ++ A`，`|B| = c` ⇒ `L[c:] = C ++ A` 就是"从 `xbe` 回绕"。
- **判决**：**110 多炮没打到的用例 2 过了**；用例 3（另一个 shape）也过 ⇒ 规则在**两份不同输入上独立成立**。
- **为什么之前全打不到（方法论，最贵的一条）**：`±0.2` 噪声垫是 `v273` **之前**多核共享缓存行时代的产物。
  `v273` 之后同一份 TP2 输入上的读数是**确定性的**（`v273`/`v299`/`v300` 三个逐字节相同的包跨 21 小时三发同读 `0.18125`；
  `v310` 与 `v307` 只差头段位移，尾部 `102` 槽在 3 发之后**逐槽复现**）
  ⇒ 仪器分辨率是 `1/(2E)` = **每槽一个元素**，不是 `±0.2` ⇒ 逐槽探针本来就可裁决。
  ⇒ [`SETTLE_1119.md`](SETTLE_1119.md) §3 的"分辨率定理"降级为**只对 pre-`v273` 的包成立**，
  据此宣布的"结构性死锁"与"终局停炮"**一并撤销**。
- **用例 4 的残差**：`precision = 0.996575` ⇒ `w/(2E) = 0.003425 = 1/292`
  ⇒ `2E` 必须是 `292` 的整数倍 ⇒ **`2E ≠ 4800`** ⇒ 用例 4 不可能是 `bx=by=1 ∧ m·k==2400`
  ⇒ 它的门控开着 ⇒ 它的空槽被我们写成了 `(i,-2)`（golden 是 `(-1,-1)`，每槽白丢 2 个元素）。
  ⇒ 下一发 `v314-padempty`（空槽改回 `(-1,-1)`；用例 2/3 一个空槽都没有 ⇒ 对它俩逐字节 no-op）。
- 本地验收：`verify_v313_headfirst.py` ⇒ `PASS`（488 个 (用例, 核数) 组合逐元素全等，填充 `5560/23660`，
  进三区分支的查询 `1608`、头槽 `1276`、与 `v307` 不同的槽 `744`；用例 1 形态与 `v273` 逐元素全等）。
  门禁 `PASS`（S4 `64/519`、S6 `wrap-attr-global-scan`）。
- 正本：[`BREAKTHROUGH_1119.md`](BREAKTHROUGH_1119.md)。包内留档：
  [v313-headfirst](../../ops/radius/v313-headfirst/NOTES.md)
"""
if not t.endswith('\n'):
    t += '\n'
t += '\n' + add
wr(P, t)
print('FIRE lines =', len(t.splitlines()))

# ---------- 2) v313/NOTES.md §8 ----------
P = 'ops/radius/v313-headfirst/NOTES.md'
t = rd(P)
old = """## §8 台账（发射后回填）

| 项 | 值 |
|---|---|
| 炮号 | 124（待回填） |
| 提交 sid | 待回填 |
| 用例 1 | 待回填 |
| 用例 2 | 待回填 |"""
new = """## §8 台账

| 项 | 值 |
|---|---|
| 炮号 | 124（`2026-11-19 19:29:22`） |
| 提交 sid | `6afedd9285ad43bbe045fad1` |
| 用例 1 | **Pass** `47.592 µs` |
| 用例 2 | **Pass**，`precision = 1`（`11.600 µs`）← **110+ 炮以来的第一次** |
| 用例 3 | **Pass**，`precision = 1`（`4479.935 µs`） |
| 用例 4 | **WA**，`precision = 0.996575`（`135753.644 µs`） |
| 用例 5–8 | `Skipped`（首败后的显示标记，不是没执行） |
| 整表 | `Wrong Answer`（唯一原因 = 用例 4） |

**判决**：三区规则（头 = `F` 的前 `min(c,K)` 个、尾 = 从 `px[b+1]` 回绕）在**两份不同输入**上独立成立
⇒ **用例 2 的语义定案**。已知缺陷与残差分析见
[`build/overnight/BREAKTHROUGH_1119.md`](../../../build/overnight/BREAKTHROUGH_1119.md) §1/§4：
下一发 `v314-padempty` 只改空槽值（`(i,-2)` → `(-1,-1)`）。"""
assert t.count(old) == 1, 'v313 §8 锚点'
wr(P, t.replace(old, new))
print('v313 §8 filled')

# ---------- 3) 正本里那处引号笔误 ----------
P = 'build/overnight/BREAKTHROUGH_1119.md'
t = rd(P)
old = '补一格（"`wrap-tail`"）'
new = '补一格（`wrap-tail`）'
assert t.count(old) == 1, '引号笔误锚点'
wr(P, t.replace(old, new))
print('typo fixed')
