# -*- coding: utf-8 -*-
"""FACTS.md §62.3 correction + §62.13 (nc banding, same-shot comparison, c5 has no redundancy)."""
import io
import hashlib
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.abspath(os.path.join(ROOT, '..', '..', '..', 'FACTS.md'))

txt = io.open(FACTS, encoding='utf-8', newline='').read()
n_before = len(txt.encode('utf-8'))
assert n_before > 440000, 'FACTS.md read looks wrong: %d B' % n_before
assert len(txt) > 200000, 'decode looks wrong: %d chars' % len(txt)
assert '## §62.13' not in txt, 'already appended'

# ---------- arithmetic, printed for the record ----------
GHZ = 1.803e9
M4 = 25757
TOT = lambda us: us * 1e-6 * GHZ            # total core-cycles across 40 cores
PC  = lambda us: us * 1e-6 * GHZ / 40       # per-core cycles
CQ  = lambda us: us * 1e-6 * GHZ * 40 / M4  # cycle per query
for tag, us in (('nc=80 (same shot)', 655.416), ('nc=40 (same shot)', 714.664),
                ('v940 best c4', 584.988), ('nc=80 model', 1639.8 * M4 / (40 * GHZ) * 1e6)):
    print('%-20s %9.3f us  per-core %12.0f cyc  cycle/query %8.1f' % (tag, us, PC(us), CQ(us)))
print('measured ratio 714.664/655.416 = %.4f  (%+.1f%%)'
      % (714.664 / 655.416, (714.664 / 655.416 - 1) * 100))

# ---------- 1) rewrite the false comparison inside §62.3 ----------
OLD = '''| | `nc=80`（建模） | `nc=40`（建模） | 判题实测 |
|---|---|---|---|
| c4 全身 | 1 639.8 | **1 342** | — |
| c4 µs | 585.741 | **479** | **714.664** |
| 模型误差 | — | **−49%** | |

⇒ **成本模型对 `nc` 的导数连符号都是错的。**（实测说 `nc` 减半会慢 9%，模型说会快 18%。）'''

NEW = '''**🔴 第一版这一节用了错的对比基准，2026-11-26 09:0x 当场改正。** 原文拿「模型算的 `nc=40`」去比「**当前最好读数** 585.741」，
而 585.741 是**另一炮**、另一版内核。`nc` A/B 是**同炮同窗口**的，必须用它自己的 `nc=80` 那一侧当基准：

| | `nc=80`（同炮） | `nc=40`（同炮） | 同炮实测变化 |
|---|---|---|---|
| 全身 cycle/查询 | 1 835 | 2 002 | **+9.1%** |
| 模型预言 | 1 835 | **1 732**（块② 减半） | **−5.6%** |

⇒ **模型对 `nc` 的导数符号仍然错**（实测变慢，模型预言变快），但**量级是 15% 的残差，不是 −49%**。

**★ 这个错本身是今天第 5 次同类错误，军规再补一句：比一个变体的读数，只能和「同一炮的对侧」比，不能和「当前最好读数」比。**
「当前最好」是从几百炮里挑出来的，它天然含窗口彩票；拿它当基准会把任何 A/B 的差值都放大成一个假差距。'''

assert txt.count(OLD) == 1, 'anchor count %d' % txt.count(OLD)
txt = txt.replace(OLD, NEW)

# ---------- 2) new section ----------
BLOCK = '''
### §62.13 ★★★ `nc` 的分档把「坐标冗余」锁死在 c4，c5 上那条 2× 根本不存在

`radius.cpp` L1701 原文（一字未改）：

```
const int nc = (a.n > 32768) ? 40 : 80;
```

配上同处 L1699 的自注「c5 `n≈61440` 走 40，c4 `n≈20480` 走 80」与 `AGENTS §0.3` 的 `n` 分箱：

| 格 | `n` | `nc` | `bn` | **每核格数** | **每核全点扫描遍数** |
|---|---|---|---|---|---|
| **c4** | ~20 480 | **80** | 40 | **2** | `ceil(80/40) = 2` |
| **c5** | ~61 440 | **40** | 40 | **1** | `ceil(40/40) = 1` |

**⇒ `nc/bn = 2` 只在 c4 成立。c5 是 `nc/bn = 1`。**

这一条同时推翻了两件我之前写过的东西：

1. **`§62.11` 里「c5 同族、省 25%」不存在** —— `redund` 那套「两格共用一次 `RadiusCellLoad`」在 c5 上是**恒等变换**，
   收益**恒 0**。`redund` 的 A/A+/B 三档**全部只对 c4 有效**，合计仍 ≤ +0.13 均分。
2. **我 `§62.6`(1) 报的「c5 解交错占机身 50.2%」是真的，但它不重复** ——
   每核把全部 `n` 点解交错**恰好一遍**（`ceil(nc/bn) = 1`），已经是理论下限。
   ⚠️ **这条非常要紧**：它意味着 **c5 的解交错不是浪费，它就是一次全量 pass**，而 c5 的 `tbest` 整格只有 `121 504 cycle/核`，
   **比我们这一遍 pass（`241 230`）还小 2 倍** ⇒ **榜首在 c5 上根本没有「把 786 KB 解交错一遍」这个动作。**
   这是 c5 唯一的、也是最硬的能力缺口证据。**它不能靠"少做几遍"修，只能靠"换个做法"或"根本不做"。**

**顺带把 L1698 那组 A/B 的语义钉死**（原文注释逐字）：
> `nc=40`：c4 714.664 / c5 **317.146**　　　`nc=80`：c4 **655.416** / c5 371.144

⇒ **两个格各自的最优都已经被代码选中**（c4 要 80、c5 要 40），阈值 32768 恰好卡在两者 `n` 分箱之间。
⇒ **`nc` 从此不是"调一调也许能省"的旋钮，它是按 `n` 分档的、逐格已最优的常量。**
（推论：`AGENTS §0.3` 若把 c4/c5 的 `n` 分箱搞错，整个 `nc` 选择就错。而那两个分箱来自 `v534-nruler` 单发，**未复测**。）

**★ 第三条军规（今天第 6 次同类）：一个"每核要做几遍"的倍数，必须从源码里的分档常量读出来，不能从"我觉得冗余很多"推出来。**
`redund` 算出「全局 1040 次 vs 13 次 = 80×」，我把它读成「每核 2×」，都停在"统计量"这一层；
**真正封印它的是 L1701 那一行** —— 而 c5 的答案是 **1 遍，无可优化**。
'''

txt = txt.rstrip('\n') + '\n' + BLOCK
io.open(FACTS, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(FACTS, 'rb').read()
print('\nFACTS.md  %d -> %d B  (+%d)  lines %d  CRLF=%d  ctrl=%d'
      % (n_before, len(raw), len(raw) - n_before, raw.count(b'\n'), raw.count(b'\r\n'),
         sum(1 for b in raw if b < 0x20 and b not in (9, 10))))
print('md5', hashlib.md5(raw).hexdigest().upper())
