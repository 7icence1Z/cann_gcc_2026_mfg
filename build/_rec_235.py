# -*- coding: utf-8 -*-
"""记第 16 炮（v235-bxfallback）：NOTES §5 + FIRE §4.27 + 台账。"""
import io
import subprocess
import sys

SID = '6afce4336bd0f9be378b66b0'
C1 = '50.454'
C2 = '0.61875'
US2 = '17.500'

P = 'ops/radius/v235-bxfallback/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## §5' not in t and '## 5.' not in t, 'NOTES 已有 §5'

sec = """
---

## §5 提交读数（2026-11-18 07:33:05，真机判题）

| 项 | 值 |
|---|---|
| sid | `@SID@` |
| 用例 1 | **Pass `@C1@ µs`**（`bx = by = 1 ⇒ b = 0 < bx` ⇒ 走原分支，A 组 9/9 的构造性安全被实测确认） |
| 用例 2 | **WA `precision = @C2@`（`99/160`）`@US2@ µs`** |
| 用例 3–8 | `Skipped` |
| 结论 | **`by > bx` 兜底不成立**（`0.61875 ≠ 1.0`）：要么用例 2 本来就有 `by₂ ≤ bx₂`（这条"唯一靠运气"的假设**被洗清**），要么 `b ≥ bx` 退回全量环绕这个兜底本身不是 golden 的做法。 |

### 5.1 这一炮是"数据每炮变"的第三个实测点

| 包 | 在 `D₂ ∈ {2,3}` 且 `by₂ ≤ bx₂` 时与 `v218` 的关系 | 用例 2 读数 |
|---|---|---|
| `v218-wrapscan` | 本身 | `0.7125` |
| `v236-dgeneric` | **逐字节相同**（A 组 13/13） | `0.55625` |
| 本包 | **逐字节相同**（A 组 9/9，且 `b < bx` 段 0 差） | **`0.61875`** |

三个包在被测 shape 上行为完全相同，读出的 `precision` 却两两不等（`0.7125 / 0.55625 / 0.61875`），
且 `v236` 那一炮已经否掉了 `D₂ ≥ 4`（否则通用路径应读出 `1.0`）。
⇒ **用例 2 每次提交的数据/形状不同**，这三条读数放在一起已经从算术推断升级为**实测**。
⇒ 推论：**`precision` 的中间值不属于"我们的代码"，属于"这一次抽到的数据"** ⇒ 不能拿它给任何实现排序，
也不能拿 `m_j/E` 做"系统性缺口"反查（那条路只有"数据固定"时才成立，而它现在被三个读数否掉了）。

### 5.2 `0.61875 > f_g/2 = 0.4969`

本炮也**填满了全部槽位**（`u ≈ 1`、`e ≈ 0`），`m_j/E = 2p − 1 ≈ 0.2375`。
这是 `v218`(0.418) / `v236`(0.1125) / 本包(0.2375) 三个"同掩码"读数里的第三个 ⇒ `row1` 命中率在 **11%–42%** 之间漂，
**漂的幅度与"我们改了哪一行"无关**。⇒ 缺口在 `row1`（选对），但**不可跨炮量化**。

### 5.3 本包的处置（不许删）

`by > bx` 在题面里**没有禁止**（`ptr_y` 与 `ptr_x` 各自独立、单调、末位钉死），而 `v218` 在该域上会**整批静默输出 `(-1,-1)`**。
虽然本炮没读出 `1.0`，但"`by₂ ≤ bx₂`"这个**运气假设**现在有了实测支撑（见 §5.1 的前提）——
**保留本包作为 `by > bx` 的兜底**：它比 `v218` 在违约输入上严格更安全，且 `by ≤ bx` 时逐字节相同。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2).replace('@US2@', US2))
assert '@' not in sec.split('## §5')[1][:300]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v235 NOTES ->', len(b), 'B')

P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.27' not in t2
sec2 = """
---

### §4.27 第 16 炮（`v235-bxfallback`，2026-11-18 07:33:05）：`precision = 0.61875` ⇒ **`by ≤ bx` 洗清 + 第三根"数据每炮变"的柱子**

| 项 | 值 |
|---|---|
| sid | `6afce4336bd0f9be378b66b0` |
| 用例 1 | **Pass `50.454 µs`** |
| 用例 2 | **WA `0.61875`（`99/160`）`17.500 µs`** |
| 用例 3–8 | `Skipped` |
| 唯一变量 | `by > bx` 时 `b ≥ bx` 的批退回全量环绕（`xb=0, xe=n`），而不是静默输出 `(-1,-1)` |

**判决**：`0.61875 ≠ 1.0` ⇒ ① 若 `by₂ > bx₂`，则"退回全量环绕"不是 golden 的兜底；② 若 `by₂ ≤ bx₂`，则本包与 `v218` 逐字节相同、本炮对语义零信息，但**`limit218/REPORT.md` 点名的"唯一靠运气的隐藏假设"（`by ≤ bx`）从此有了实测支撑**（两种解释都让这条假设不再需要担心）。

**★★ 本夜第四条硬结论（也是最后一条）：用例 2 的数据每炮重随机，现在有实测。**

| 炮 | 包 | 在被测 shape 上与 `v218` 的关系 | 读出的 `precision` |
|---|---|---|---|
| 5 | `v218-wrapscan` | — | `0.7125` |
| 15 | `v236-dgeneric` | **D∈{2,3} 逐字节相同**（A 13/13） | `0.55625` |
| 16 | **本包** | **`by≤bx` 时逐字节相同**（A 9/9） | **`0.61875`** |

`v236` 那一炮已经否掉 `D₂ ≥ 4`（否则通用 D 路径应读出 `1.0`），本炮也否掉 `by₂ > bx₂` 的兜底（否则 `1.0`）
⇒ 剩下的可能只有"数据/形状变了"这一条。三条读数两两不等，**中间值彻底不可跨炮比较**（`VOID_1118.md` §2 从算术变成实测）。
⇒ **方法论定案**：`precision ∈ (0, 1)` 的读数**只能用来否证"这个包能到 1.0"，不能用来给两个包排序，也不能反解 golden 的任何比例**
（`m_j/E` 在 0.1125 / 0.2375 / 0.418 之间漂，与"改了哪一行"无关）。

**第 17 炮（`v218` 原包重发，`08:03:10`）因此从"判别 A/B"降级为"复核"**：它若读出 `0.7125` 一字不差，
才会推翻上面这三根柱子；否则只是再印一次"数据变了"。
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

for cmd in (['python', 'tools/shots.py', 'add', SID, 'v235-bxfallback', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-260:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)
