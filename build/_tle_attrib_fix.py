# -*- coding: utf-8 -*-
"""Record the TLE-attribution correction raised by the user at 17:3x:
the v267/v249 TLE proves the single-core config was *marginal*, not that our
code deterministically times out. Writes into FIRE §4.49, AGENTS.md, and the
upstream CORRECTION doc (also fixes its swapped n/m naming).
"""
import io
import os

def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()

def write(p, t):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)

def qc(p):
    t = read(p)
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
    print('%-34s bytes=%-7d ctrl=%d CR=%d' % (os.path.basename(p), len(t.encode()), len(ctrl), t.count('\r')))
    assert not ctrl and t.count('\r') == 0

# ============================ 1. FIRE_1118.md §4.49 ============================
FIRE = os.path.join('build', 'overnight', 'FIRE_1118.md')
t = read(FIRE)
anchor = '**台账**：`build/shotlog.tsv` 已记；包 `NOTES.md` §5 已记；`shots_verify.py` 83/83。'
assert t.count(anchor) == 1

addendum = anchor + r'''

**🔁 归因订正（2026-11-18 17:3x，用户提出："前面的那个 TLE 可能是服务器因素而非我们的因素"）**

本节上面那句"整包单核不能用于测量"**结论保留、归因必须收窄**：TLE 只能证明单核配置是**踩线**的，
**不能证明"我们的代码必然超时"**。三发单核的对照：

| 试验 | 配置 | 结果 |
|---|---|---|
| `v247-onecore`（10:49:43） | `block_dim = 1` | **无 TLE**（用例 1 `441.317 µs` Pass、用例 2 WA `0.81875`） |
| `v249-localone`（11:00:19） | `block_dim = 1` | **`case6` TLE** |
| `v267-onecorerep`（16:47:19） | `block_dim = 1`，与 `v247` **8 文件逐字节相同** | **`case5` TLE** |

⇒ ① **"炸哪一格"不可复现**：同一份字节，一发完全跑完、一发炸在 `case5`、另一包炸在 `case6`
   ⇒ 触点是一个**变量**（节点负载 / 该次 `case5`、`case6` 的输入大小 / 排队），不是代码里的固定工作量。
   这与"用例输入每炮重抽"（`EVID_1118_17xx.md` §1）**方向一致**：输入一变，`case5/6` 的规模就变。
⇒ ② **但配置仍是必要条件**：84 炮里"整包单核"只有这 3 发，TLE 也只发生在这 3 发里
   （`2/3` vs `0/81`，Fisher 精确检验 `p ≈ 8.6e-4`）⇒ **不能把 TLE 全推给服务器**：
   单核把用例 3–8 推到门限附近，服务器波动 / 输入变大只是**扣扳机**的那一下。
⇒ ③ **操作性结论不变**：整包单核有 `2/3` 的概率整表被抹 ⇒ 不可用于测量；
   但措辞要改成"**单核 = 踩线 + 触发不确定**"，**不是**"我们的单核实现会 TLE"。
   `v249-localone/NOTES.md` §5.2 当时就是这么记的（"踩线 + 判题机负载波动"），本节原措辞比它硬，现按它收回。
⇒ ④ 这反而**增强**了 §4.50 规模门控的正确性：它把用例 3–8 一律留在多核，
   是**从根上去掉踩线**，而不是去赌节点负载。'''
t = t.replace(anchor, addendum)
write(FIRE, t)
qc(FIRE)

# ============================ 2. AGENTS.md ============================
A = 'AGENTS.md'
t = read(A)
old = ('**⚠️ 第 38 炮（`v267-onecorerep`，16:47:19）判 TLE，整张用例表被清空 —— 见 '
       '[`build/overnight/FIRE_1118.md`](build/overnight/FIRE_1118.md) §4.49。'
       '「整包单核」这条路线不能用于测量：同字节两发，一发读 `0.81875`、一发全空。**')
new = (old + '\n'
       '**⚠️ 但 TLE 的归因要收窄（用户 17:3x 提示"可能是服务器因素"）**：TLE 只证明单核**踩线**，'
       '**不证明我们会必然超时** —— 3 发单核里 `v247` 完全跑完、`v249` 炸在 `case6`、`v267` 炸在 `case5`'
       '（与 `v247` 逐字节相同）⇒ **"炸哪一格"不可复现**（触点 = 节点负载 / 该次输入大小）。'
       '配置仍是必要条件（`2/3` vs `0/81`，Fisher `p ≈ 8.6e-4`）⇒ 操作性结论不变（不可用于测量），'
       '但**别写成"我们的单核实现会 TLE"**。见 [`build/overnight/FIRE_1118.md`](build/overnight/FIRE_1118.md) §4.49 归因订正。')
assert t.count(old) == 1
t = t.replace(old, new)
write(A, t)
qc(A)

# ============================ 3. CORRECTION_1118_16xx.md ============================
C = os.path.join('build', 'retro', 'CORRECTION_1118_16xx.md')
t = read(C)
old2 = ('2. **一个用例 TLE ⇒ 整张用例表被清成 `Skipped`**（第二次实证）⇒ **单核路线在"测量"意义上不可用**，\n'
        '   必须做规模门控。')
new2 = (old2 + '\n'
        '   ⚠️ **归因订正（2026-11-18 17:3x，用户提示"可能是服务器因素而非我们的因素"）**：三发单核的对照是\n'
        '   `v247` **无 TLE** / `v249` **`case6` TLE** / `v267` **`case5` TLE**（`v267` 与 `v247` 8 文件逐字节相同）\n'
        '   ⇒ **炸哪一格不可复现** ⇒ 触点含"节点负载 / 该次输入大小"这类变量，不能断言"我们的实现必然超时"。\n'
        '   配置仍是必要条件（`2/3` vs `0/81`，Fisher `p ≈ 8.6e-4`）⇒ **操作性结论不变**（单核不可用于测量，\n'
        '   须做规模门控），但**归因改成"踩线 + 触发不确定"**。详见 '
        '[`FIRE_1118.md`](../overnight/FIRE_1118.md) §4.49 的"归因订正"块。')
assert t.count(old2) == 1
t = t.replace(old2, new2)

old3 = '// 变量名按本仓 op_host 的口径：n = x 点数（= 查询数），m = y 点数'
new3 = ('// 变量名按本仓 op_host 的口径：**n = x 点数（池大小）、m = y 点数（查询数 = 并行轴）**\n'
        '//   （原稿此处把 n/m 写反了：kernel 按 `args_.q0 = m*bid/bn` 切查询 ⇒ 并行轴是 m。\n'
        '//    落地版 `v268-gated` 已按 m 实现，见 `ops/radius/v268-gated/NOTES.md` §1.1。）')
assert t.count(old3) == 1
t = t.replace(old3, new3)
write(C, t)
qc(C)
print('done')
