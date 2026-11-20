# -*- coding: utf-8 -*-
"""记第 33 炮 v257-halfmark（0.25）+ 判决报告。不发提交。"""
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
r = [x for x in rows if x[1] == 'v257-halfmark'][0]
print('台账行:', r)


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
p = ROOT / 'ops/radius/v257-halfmark/NOTES.md'
t = rd(p)
frag = ('sid `@SID@`\n\n| 项 | 值 |\n|---|---|\n| 用例 1 | **Pass `@C1@ µs`** |\n'
        '| 用例 2 | **WA `0.25`，`@C2@ µs`** |\n| 用例 3–8 | `Skipped` |\n\n'
        '**`0.25` 正好等于"被标记的槽数 / 2E"** ⇒ 后半程 `[m/2, m)` 的槽**全部对上**。\n'
        '⇒ ① 我预估的三个值里命中的是"缺口完全落在**切分线之外**"这一支，不是尾部；\n'
        '⇒ ② **"标记之外"= 前半程 `[0, m/2)`** ⇒ 14.4% 的缺口全在**查询区间的前半段**；\n'
        '⇒ ③ 由第 31 炮反解：前半程命中 `0.85E − 0.5E = 0.35E`，占前半程 `0.5E` 的 **70%**。\n'
        '⇒ ④ 所以缺口形态是 **"15% 的查询（前缀）整段不可达"** 或 **"前半程里 30% 的槽散落不可达"**，两者本炮不可分。\n\n'
        '### 与上一炮联立的判决\n\n'
        '- **`row0` = 全局号 `i` 被正向确证**（后半程全对，不是 99.375%、不是 85%）；\n'
        '- **M2（golden 侧 row0 异常）均匀散布这一支被否**（它预测本炮 `0.2125`，实测 `0.25`）；\n'
        '- 缺口是**位置性**的，且位于前半段 ⇒ 倾向 **M1（我们的写入覆盖）**。\n\n'
        '⚠️ 我在本包 §2 表里写的 "M2 集中尾部 ⇒ 0.2485" 那一行**标错了**：标记区 = 后半程时，落在尾部的缺口会吃掉标记区的 15%\n'
        '（预测 `0.175`）。真正给出 `0.25` 的只有"缺口全在前半程"这一支。\n')
frag = (frag.replace('@SID@', r[2])
        .replace('@C1@', r[3].split()[-1].rstrip('us'))
        .replace('@C2@', r[4].split()[-1].rstrip('us')))
assert '> 待填。' in t
wr(p, t.replace('> 待填。', frag))

# ---- 2) FIRE §4.44 ----
pf = ROOT / 'build/overnight/FIRE_1118.md'
t = rd(pf)
anchor = '## 5. 当前已排除清单（别重复打）'
assert t.count(anchor) == 1
add = '''### §4.44 第 33 炮 `v257-halfmark`（sid `6afd27a785ad43bbe04a4805`）——**判决 M1/M2：用例 2 = `0.25`**
用例 1 **Pass `45.480 µs`** / 用例 2 **WA `0.25`（`16.513 µs`）**。
唯一变量：哨兵的 `row0` 由"全槽 `i`"改成"`i >= m/2 ? i : -3`"（`-3` 不在 golden 值域 ⇒ 前半程主动放弃，做对照）。
**`0.25` 恰好等于标记槽数 / `2E` ⇒ 后半程 100% 全部对上。**
⇒ ① **`row0` = 全局号 `i` 被正向确证**（100%，不是 85%）；
⇒ ② M2"均匀散布"被否（它预测 `0.2125`），任何"缺口在尾部"的机制也被否（预测 `0.175`）；
⇒ ③ 缺口全在**前半程** `[0, m/2)`：由第 31 炮反解得前半程命中 `0.35E / 0.5E = 70%`；
⇒ ④ 形态只剩两种：**15% 查询的前缀整段不可达**，或**前半程里 30% 的槽散落不可达**。
⇒ ⑤ 立刻推出**当前结构天花板** `= 0.85 × 0.99375 = 0.8447`，而第 23 炮 `v247` 读 `0.81875` = 天花板的 **97%**
⇒ 与"我们的环绕+全局号语义基本正确、覆盖漏洞才是拦路虎"自洽，详见 [`build/anchor/ANCHOR_REPORT.md`](../anchor/ANCHOR_REPORT.md) §10。
⚠️ 本包 NOTES §2 里"M2 集中尾部 ⇒ 0.2485"那一行标错了（应为 `0.175`），已在 §6 更正。

'''
wr(pf, t.replace(anchor, add + anchor))

# ---- 3) 报告追加 §10/§11 ----
prep = ROOT / 'build/anchor/ANCHOR_REPORT.md'
t = rd(prep)
extra = '''
## §10 第 33 炮判决（`v257-halfmark`，2026-11-18 12:19:47，sid `6afd27a785ad43bbe04a4805`）

用例 1 **Pass `45.480 µs`** / 用例 2 **WA `0.25`（`16.513 µs`）**。

设计：哨兵的 `row0` 只在 `i >= m/2` 写有效锚点 `i`，前半程写 `-3`（不在 golden 值域，永不匹配）。

### 读数 `0.25` 的含义（这一步是精确的，不是估计）

标记的槽数 = `ceil(m/2)·k = E/2`（`m` 偶），`p = 0.25` ⇒ `matched = 0.5E = 标记槽数`
⇒ **后半程 `[m/2, m)` 的每一个槽都让 `row0` 对上了**。

⇒ **`row0` = 全局号 `i` 从"相容"升级为"正向确证"**：不是 85%，是 **100%**。
⇒ M2"14.4% 均匀散布"被否（预测 `0.2125`）；"缺口在尾部"也被否（预测 `0.175`）。
⇒ 缺口 **100% 落在前半程** `[0, m/2)`，且由第 31 炮反解：前半程命中 `0.85E − 0.5E = 0.35E`，即前半程的 **70%**。

### 形态只剩两种

| | 形态 | 下一发判别 |
|---|---|---|
| A | **前 15% 的查询整段不可达**（前缀洞） | 只标记 `[0, m/4)` ⇒ `p ≈ 0.05` |
| B | **前半程里 30% 的槽散落不可达** | 只标记 `[0, m/4)` ⇒ `p ≈ 0.0875` |
| C | 缺口在 `[m/4, m/2)` | 只标记 `[0, m/4)` ⇒ `p ≈ 0.125` |

一发三选一（`0.05 / 0.0875 / 0.125`），互相差 6 个槽以上。

## §11 这一发改变了什么（结论与风险）

### 11.1 当前的结构天花板

若缺口是"15% 的查询整段不可达"，则**任何**语义变体的上限是

```
p_max = (row0 全对 + row1 全对) / 2 = 0.85 × 0.99375 = 0.8447
```

### 11.2 与历史最高读数的关系（重要）

第 23 炮 `v247-onecore`（kernel 与 `v218` **逐字节相同**）读 **`0.81875`** = 天花板的 **97%**。
若天花板真是 `0.8447`，那 `v247` 已经"把覆盖到的 85% 的槽里 97% 都写对了"⇒
**我们的"环绕扫描 + 全局 `row1`"语义很可能是对的，`8/8` 的唯一拦路虎就是这个覆盖漏洞。**

### 11.3 但有一条必须先解决的矛盾（不许当证据用）

第 30 炮 `v254`（只把**第 0 个**真命中写进槽 0）的 `row1` 命中只有 **2 个槽**；
而 `v218`/`v247` 若按 `0.8447` 天花板换算，`row1` 命中是 **55–79%** 的槽。
**同一条扫描循环产出的第 0 个元素，不可能 2.5% 对得上而整体 79% 对得上。**
⇒ 三条路只剩一条：(a) 两次抽到的 shape/数据差异极大（`v247` 与 `v218` 同 kernel 差 0.106，已证明抽签摆动很大）；
(b) 我们的命中列表是"整体错位"的；(c) `v254` 的 `kcap = 1` 路径确实与 `kcap = k` 不同（尚未排除）。

**在这条定案前，"语义基本正确"只是自洽，不是证据。**

### 11.4 下一步（各 1 发，按信息量排序）

1. **只标记 `[0, m/4)`**：一発判 A/B/C（`0.05 / 0.0875 / 0.125`）⇒ 直接决定要不要去找"块覆盖"代码。
2. 若判 A（前缀洞）：查 `GetBlockNum()` 与平台实跑块数、以及 `q0 = m·bid/bn` 在 `bn > 实跑块数` 时的落空区间。
3. 若判 B/C：说明不是"整段"，而是写入被部分丢弃 ⇒ 查写入越界/对齐（AGENTS §4.1 的 32 B 写粒度纪律）。
'''
wr(prep, t + extra)

# ---- 4) 校验 ----
rr = subprocess.run([sys.executable, str(ROOT / 'tools/shots_verify.py')], cwd=str(ROOT),
                    capture_output=True, text=True, errors='replace')
print('shots_verify rc =', rr.returncode)
print((rr.stdout or '')[-200:])
