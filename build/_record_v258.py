# -*- coding: utf-8 -*-
"""记第 34 炮 v258-quartermark（0.125）+ 更新报告。不发提交。"""
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
subprocess.run([sys.executable, str(ROOT / 'tools/shots.py'), 'sync'], cwd=str(ROOT),
               capture_output=True, text=True, errors='replace')
subprocess.run([sys.executable, str(ROOT / 'tools/shots.py'), 'table', '--tsv'], cwd=str(ROOT),
               capture_output=True, text=True, errors='replace')
rows = [l.split('\t') for l in io.open(ROOT / 'build/shotlog.tsv', encoding='utf-8', newline='')
        .read().replace('\r\n', '\n').split('\n') if l.strip() and not l.startswith('#')]
r = [x for x in rows if x[1] == 'v258-quartermark'][0]
c1 = r[3].split()[-1].rstrip('us')
c2 = r[4].split()[-1].rstrip('us')
print('台账行:', r, '| c1 =', c1, '| c2 =', c2)


def rd(p):
    return io.open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')


def wr(p, t):
    b = t.encode('utf-8')
    assert b.count(b'\r\n') == 0, p
    bad = sorted({hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, (p, bad)
    Path(p).write_bytes(b)
    print('写出 %-48s %d B' % (p, len(b)))


# ---- 1) NOTES §6 ----
p = ROOT / 'ops/radius/v258-quartermark/NOTES.md'
t = rd(p)
frag = """sid `@SID@`

| 项 | 值 |
|---|---|
| 用例 1 | **Pass `@C1@ µs`** |
| 用例 2 | **WA `0.125`，`@C2@ µs`** |
| 用例 3–8 | `Skipped` |

**`0.125` = 标记槽数 `0.25E` / `2E` ⇒ 第一个四分之一 `[0, m/4)` 全部对上。**

⇒ 我在 §2 里押的 **A（前缀洞）被否**：`0.05` 没出现。
⇒ 与第 33 炮（后半程 `[m/2, m)` 全对）联立，四个象限的实测有效量是：

| 象限 | 实测有效 |
|---|---|
| Q1 `[0, m/4)` | **`0.25E`（100%）** |
| Q2 `[m/4, m/2)` | **`0.10E`（40%）** ← 缺口全在这里 |
| Q3 `[m/2, 3m/4)` | **`0.25E`（100%）** |
| Q4 `[3m/4, m)` | **`0.25E`（100%）** |

合计 `0.85E`，与第 31 炮的 `0.425` 自洽。

⇒ **结论：缺口不是前缀洞，而是一条"中段带"**。若它是连续的，则必为 `[0.35m, 0.5m)`（宽 `0.15m`，右端正好落在 `m/2`）。
⇒ 副产品：**"块覆盖不足"这一支大幅走弱**——整段块丢失只会造成前缀或后缀洞，而这里 Q1/Q3/Q4 都是满的。
"""
frag = frag.replace('@SID@', r[2]).replace('@C1@', c1).replace('@C2@', c2)
assert '> 待填。' in t
wr(p, t.replace('> 待填。', frag))

# ---- 2) FIRE §4.45 ----
pf = ROOT / 'build/overnight/FIRE_1118.md'
t = rd(pf)
anchor = '## 5. 当前已排除清单（别重复打）'
assert t.count(anchor) == 1
add = """### §4.45 第 34 炮 `v258-quartermark`（sid `@SID@`）——缺口**不在前缀**：用例 2 = `0.125`
用例 1 **Pass `@C1@ µs`** / 用例 2 **WA `0.125`（`@C2@ µs`）**。
唯一变量（相对第 33 炮）：有效锚点区 `i >= m/2` → `i < m/4`。
**`0.125` = 标记槽数 / `2E` ⇒ `[0, m/4)` 全部对上** ⇒ 我押的"前缀洞"被否。
四象限实测：**Q1 100%、Q2 40%、Q3 100%、Q4 100%**（合计 `0.85E`，与第 31 炮自洽）
⇒ 缺口是**中段带**，连续情形下必为 `[0.35m, 0.5m)`。
⇒ **"整段块丢失"这一支大幅走弱**（那只会给前缀/后缀洞）。详见 [`build/anchor/ANCHOR_REPORT.md`](../anchor/ANCHOR_REPORT.md) §12。

"""
add = add.replace('@SID@', r[2]).replace('@C1@', c1).replace('@C2@', c2)
wr(pf, t.replace(anchor, add + anchor))

# ---- 3) 报告 §12 ----
prep = ROOT / 'build/anchor/ANCHOR_REPORT.md'
t = rd(prep)
extra = """
## §12 第 34 炮（`v258-quartermark`，`@TS@`，sid `@SID@`）——缺口是**中段带**，不是前缀洞

用例 1 **Pass `@C1@ µs`** / 用例 2 **WA `0.125`（`@C2@ µs`）**。
唯一变量：有效锚点从 `i >= m/2` 改成 `i < m/4`。

`0.125` = 标记槽数（`0.25E`）/ `2E` ⇒ **`[0, m/4)` 全部对上** ⇒ §11.4 押的 **A（前缀洞）被否**。

### 12.1 四象限实测（这是目前最硬的一张表）

| 象限 | 实测有效槽数 | 有效率 | 证据 |
|---|---|---|---|
| Q1 `[0, m/4)` | `0.25E` | **100%** | 本炮 `0.125` |
| Q2 `[m/4, m/2)` | `0.10E`（反解） | **40%** | 第 31 炮 `0.85E` − 其余三象限 |
| Q3 `[m/2, 3m/4)` | `0.25E` | **100%** | 第 33 炮 `0.25`（后半程整体 100%） |
| Q4 `[3m/4, m)` | `0.25E` | **100%** | 同上 |

合计 `0.85E`，与第 31 炮的 `0.425` 完全自洽 ⇒ 三次读数彼此封闭、无自由参数。

### 12.2 这一发杀掉了什么

- **前缀洞（A）**：死。Q1 是满的。
- **整段块丢失**：大幅走弱。`GetBlockNum()` 若小于实跑需求，丢的一定是**末尾**的块（后缀洞），而 Q4 是满的；
  反过来"平台多跑了块"也不会造成中段洞。
- **"我们的 kernel 少写了一段连续查询"**：仍活着，但必须解释为什么洞**两端都满**。

### 12.3 还活着的形态

| | 形态 | 下一发判别 |
|---|---|---|
| **C1** | 连续带 `[0.35m, 0.5m)`（宽 `0.15m`，右端卡在 `m/2`） | 只标记 `[m/4, 3m/8)` ⇒ `p ≈ 0.0497`（`16/320`） |
| **C2** | Q2 里 40% 有效、散落 | 同上 ⇒ `p ≈ 0.025`（`8/320`） |
| **C3** | 洞 = `[3m/8, m/2)`（`0.125m`，与 `0.15m` 不符，仅作 sanity 支） | 同上 ⇒ `p ≈ 0.0625`（`20/320`） |

`16 / 8 / 20` 三者互差 ≥ 8 个槽，单发可判。

### 12.4 为什么这条带很可能是 **y 批**的边界

`0.15m` 宽、两端"齐"、且完全位于 Q2 ⇒ 最自然的解释是**某几个 y 批的查询**在 golden 里 `row0` 不是 `i`。
但第 32 炮已证：那些槽的 `row0` **也不是 `i − py[b]`**（全局部号只对上 `2.5%`）。
⇒ 若这是批效应，golden 在这些槽里写的是**第三种东西**（既非全局号、也非批内号）。
⇒ 因此下一炮除了定位边缘，还应该另配一发"**值扫描**"：把 `row0` 换成候选值（`-1` 已被第 30 炮反向排除：
`v186` 全空探针读 `1/160`，若中段带是 `(-1,-1)` 空槽，`v186` 会读约 `0.15`）。
"""
extra = (extra.replace('@TS@', r[0]).replace('@SID@', r[2])
         .replace('@C1@', c1).replace('@C2@', c2))
wr(prep, t + extra)

rr = subprocess.run([sys.executable, str(ROOT / 'tools/shots_verify.py')], cwd=str(ROOT),
                    capture_output=True, text=True, errors='replace')
print('shots_verify rc =', rr.returncode)
print((rr.stdout or '')[-120:])
