# -*- coding: utf-8 -*-
"""记第 26/27/28 炮（单槽探针三连）进台账：包 NOTES §6 + FIRE_1118.md §4.37–§4.39。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')

SHOTS = [
    dict(dir='v248-probe0', sid='6afd193b85ad43bbe02ba4b6', c1='50.911', c2='0.3625', c2us='16.450',
         desc='单槽探针 + 起点 `px[b]` + 全局号 `row1` + **批内局部号剔除**（底座原样）', sec='4.37',
         r='34', note='探针基线（其余两炮都跟它比）'),
    dict(dir='v251-probe0local', sid='6afd1a0485ad43bbe02d5e6f', c1='39.664', c2='0.31875', c2us='10.487',
         desc='单槽探针 + 全局号剔除 + **`row1` 换成批内局部号 `j − xb`**', sec='4.38',
         r='20', note='局部号比全局号**更差** ⇒ `row1` 坐标系 = 全局号（`H_local` 第二次被否）'),
    dict(dir='v252-probe0gexcl', sid='6afd1b0c85ad43bbe02f7f12', c1='54.245', c2='0.38125', c2us='15.910',
         desc='单槽探针 + 全局号 `row1` + **题面字面的门控全局号剔除 `j == i`**', sec='4.39',
         r='40', note='全局号剔除比局部号**好一点**（`r` 34→40），方向与题面 L279 一致，但远不到满分'),
]

PROBE_THEORY = """
### 探针的正确算式（2026-11-18 11:3x 更正，**上一版算错了一次**）

`p = (u + r + 2e)/(2E)`（`u` = 两边都非空的槽、`r` = 其中两元素都相等的槽、`e` = 两边都空的槽）。
探针只写每个查询的**第 0 槽**（其余 `(-1,-1)`），所以：

- `u ≈ M·g`（`M` = 查询数、`g` = 找得到命中的查询占比；稠密数据下 `g ≈ 1`）——**每个填了的槽都白送 1 分（`row0 = i` 两边都对）**；
- `e ≈ E/160`（golden 的空槽就那么多）；
- 于是 `p ≈ (M + r + 2e)/(2E) = 1/(2K) + r/(2E) + e/E`。

⇒ 读数**不是** `f/K`（我 11:2x 那一版把 `u` 漏了，已改）。由 `r ≤ u ≤ M` 得**与 `E` 无关的硬界**：

> **`p ≤ 1/K + e/E = 1/K + 0.00625`** ⇒ 三炮最高读数 `0.38125` ⇒ **`K₂ ≤ 2`**（本夜第一次拿到 `K` 的上界）

取 `K₂ = 2`（⇒ `E₂ = 160` 时 `M₂ = 80`）反解 `r = 320p − 82`：

| 炮 | 包 | `p` | 反解 `r`（第 0 槽对上的查询数，`M=80`） | 含义 |
|---|---|---|---|---|
| 26 | `v248-probe0` | `0.3625` | **34** | 42% 的查询第一条命中对 |
| 27 | `v251-probe0local` | `0.31875` | **20** | 换成局部号后掉到 25% ⇒ **坐标系是全局号** |
| 28 | `v252-probe0gexcl` | `0.38125` | **40** | 换成题面字面的全局号剔除后回到 50%（**方向对，但没解决**） |

**结论**：坐标系（全局号）、剔除基准（全局号 `j == i`，题面 L279）都被这三炮排到了正确的一侧，
但"第一条命中"仍有一半的查询对不上 ⇒ 病灶在**扫描起点**或**取哪几个**，不在值域。
"""

for s in SHOTS:
    p = ROOT / ('ops/radius/%s/NOTES.md' % s['dir'])
    t = io.open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    frag = """sid `__SID__`

| 项 | 值 |
|---|---|
| 用例 1 | **Pass `__C1__ µs`** |
| 用例 2 | **WA `__C2__`，`__C2US__ µs`** |
| 用例 3–8 | `Skipped` |

语义：__DESC__。

**读数解释**（算式见 `build/overnight/FIRE_1118.md` §4.37）：`r = 320p − 82` ⇒ **`r = __R__`**
（`K₂ = 2`、`M₂ = 80`、`E₂ = 160` 口径；第 0 槽"两个元素都对"的查询数）。__NOTE__
""".replace('__SID__', s['sid']).replace('__C1__', s['c1']).replace('__C2__', s['c2']) \
        .replace('__C2US__', s['c2us']).replace('__DESC__', s['desc']) \
        .replace('__R__', s['r']).replace('__NOTE__', s['note'])
    if '> 待填。' in t:
        t = t.replace('> 待填。', frag)
    else:
        t = t.rstrip() + '\n\n' + frag
    io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
    b = Path(p).read_bytes()
    assert b.count(b'\r\n') == 0, p
    bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, (p, bad)
    print('OK %-40s %6d B' % (str(p).replace(str(ROOT) + '\\', ''), len(b)))

fp = ROOT / 'build/overnight/FIRE_1118.md'
t = io.open(fp, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '§4.37' not in t
if not t.endswith('\n'):
    t += '\n'
t += '\n### §4.37–§4.39 单槽探针三连（2026-11-18 11:1x–11:3x）——第一次拿到 `K₂ ≤ 2`\n' + PROBE_THEORY
for s in SHOTS:
    t += """
#### §%s 第 %d 炮 `%s`（sid `%s`）用例 2 = `%s`

语义：%s。用例 1 **Pass `%s µs`**、用例 2 **WA `%s`（`%s µs`）**、用例 3–8 `Skipped`。
反解 `r = 320p − 82` ⇒ **`r = %s`**。%s
""" % (s['sec'], 26 + SHOTS.index(s), s['dir'], s['sid'], s['c2'], s['desc'], s['c1'],
       s['c2'], s['c2us'], s['r'], s['note'])
io.open(fp, 'w', encoding='utf-8', newline='\n').write(t)
b = Path(fp).read_bytes()
assert b.count(b'\r\n') == 0
bad = sorted({hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'})
assert not bad, bad
print('OK FIRE_1118.md %d B crlf=0 ctrl=0' % len(b))
