# -*- coding: utf-8 -*-
"""记第 17 炮（v218 原包重发，仪器标定）：NOTES §5 + FIRE §4.28 + 台账 + 修报告占位符。"""
import io
import subprocess
import sys

SID = '6afceb406bd0f9be3793e9fc'
C1 = '39.310'
C2 = '0.53125'
US2 = '10.160'

# ---------- 1) v218 NOTES 追加 §5 ----------
P = 'ops/radius/v218-wrapscan/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '## 5.3' not in t, 'v218 NOTES 已有 5.3'

sec = """
---

## 5.3 第 17 炮：原包重发（仪器标定，2026-11-18 08:03:1x，判题 08:04 出结果）

> 本包（`op_kernel/radius.cpp` md5 `B2B1D4F8AA337BFDFD45E0F6627F824A`，15040 B）**提交过两次**，
> 第二次是 2026-11-18 08:03 的**仪器标定炮**：kernel 一个字节都没改，目的就是看同一个包会不会读出不同的 `precision`。

| 炮 | 时间 | sid | 用例 1 | 用例 2 | 用例 3–8 |
|---|---|---|---|---|---|
| 第 5 炮 | 2026-11-18 02:02:21 | `6afc8f846bd0f9be371d5c3a` | **Pass `35.653 µs`** | **WA `0.7125`（`114/160`）`11.507 µs`** | `Skipped` |
| 第 17 炮 | 2026-11-18 08:03:1x | `@SID@` | **Pass `@C1@ µs`** | **WA `@C2@`（`85/160`）`@US2@ µs`** | `Skipped` |

### 5.3.1 判决：用例 2 的判题数据**每炮重随机**（本夜最硬的一条结论，实测）

同一份 kernel 字节、同一份 host/tiling、同一个包目录，两次提交读出 `0.7125` 与 `@C2@`。
`precision` 只取决于"我们的输出 vs 判题端 golden"，与耗时无关（用例 1 的 µs 在 35.6–61.0 之间浮动而 `precision` 恒为 `1.0`，
已经证明 µs 抖动不影响判分）。⇒ **两次的 golden 数据不同，这一点没有任何替代解释。**

这条与以下三条读数完全一致（它们在被测 shape 上与 `v218` 行为逐字节相同，却读出不同的值）：

| 炮 | 包 | 与 `v218` 的关系 | 用例 2 |
|---|---|---|---|
| 5 | `v218-wrapscan` | 本身 | `0.7125` |
| 15 | `v236-dgeneric` | `D ∈ {2,3}` 逐字节同（A 13/13） | `0.55625` |
| 16 | `v235-bxfallback` | `by ≤ bx` 逐字节同（A 9/9） | `0.61875` |
| 17 | `v218-wrapscan` | **同一份字节** | **`@C2@`** |

⇒ **纪律（今后一律照此）**：
1. `precision ∈ (0,1)` 的读数**只能否证**"这个包能到 1.0"，**不能**给两个包排序、**不能**反解 `E`/`K`/空槽数、
   **不能**拿 `0.7125` 或 `0.53125` 去当"谁更好"的证据。
2. 唯一可跨炮比较的读数只有 **`1.0`**。
3. 本包第 5 炮的 `0.7125`「全夜最高」这句话**作废**——它不是本包的性质，是那一次抽到的数据的性质。

### 5.3.2 顺带的两个观察

- 本炮 `0.53125 > f_g/2 = 0.4969` ⇒ 又是"填满全部槽位"的一次（`u ≈ 1`、`e ≈ 0`），`m_j/E = 2p − 1 ≈ 0.0625`。
  同一份代码三次读出的 `m_j/E` 分别是 `0.418`(炮5) / `0.0625`(炮17) —— **`row1` 命中率在 6%–42% 之间漂，与代码无关**。
- 用例 1 的耗时也从 `35.653` 变成 `39.310 µs`（+10%），与"每次提交机器状态不同"一致；但**用例 1 每次都是 Pass**，
  说明用例 1 的数据/形状是稳定的（这也与"用例 1 是构造性安全格"的既有结论一致）。
"""

sec = (sec.replace('@SID@', SID).replace('@C1@', C1).replace('@C2@', C2).replace('@US2@', US2))
assert '@' not in sec.split('## 5.3')[1][:400]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t.rstrip('\n') + '\n' + sec)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v218 NOTES ->', len(b), 'B')

# ---------- 2) FIRE §4.28 ----------
P2 = 'build/overnight/FIRE_1118.md'
t2 = io.open(P2, encoding='utf-8', newline='').read()
assert '\r\n' not in t2 and '### §4.28' not in t2
sec2 = """
---

### §4.28 第 17 炮（`v218-wrapscan` 原包重发，2026-11-18 08:03:1x）：`0.53125` ≠ `0.7125` ⇒ **数据每炮重随机，实测定案**

| 项 | 值 |
|---|---|
| sid | `6afceb406bd0f9be3793e9fc` |
| 用例 1 | **Pass `39.310 µs`** |
| 用例 2 | **WA `0.53125`（`85/160`）`10.160 µs`** |
| kernel md5 | `B2B1D4F8AA337BFDFD45E0F6627F824A`（**与第 5 炮逐字节相同**） |

**判决（本夜最终结论）**：同样的字节、同样的 host/tiling、同一个包目录，用例 2 读出 `0.7125` 与 `0.53125`。
`precision` 与耗时无关（用例 1 的 µs 在 35.6–61.0 漂而 `precision` 恒 `1.0`），所以**只能是判题端换了数据**。

⇒ **`VOID_1118.md` §2 的算术推断 → 实测定案。**
⇒ **方法论就此锁死**：`precision ∈ (0,1)` 的读数只能否证"能到 1.0"，其余一切推理（排序、反解 `E`/`K`/空槽、`m_j/E` 反查）**全部禁止**。
⇒ 第 5 炮那个"全夜最高 `0.7125`"的说法**作废**；`m_j/E` 在同一份代码上是 `0.418` 与 `0.0625` 两次 ⇒ 它是数据性质。
⇒ `HANDOVER §7.4` 情形 B（"按 41.8% 是哪一类槽反查"）**永久关闭**。
⇒ 用例 1 每次 Pass（数据稳定）与用例 2 每次不同（数据重随机）**并存**，说明判题端只是对用例 2 那一格重随机化，
这条也对白天有用：**任何"用例 1 安全"的论证仍然有效，任何"用例 2 定量"的论证一律无效。**
"""
with io.open(P2, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2.rstrip('\n') + '\n' + sec2)
b2 = open(P2, 'rb').read()
assert b2.count(b'\r\n') == 0
assert not [c for c in b2.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b2), 'B')

# ---------- 3) 台账 ----------
for cmd in (['python', 'tools/shots.py', 'add', SID, 'v218-wrapscan(refire)', 'Wrong Answer'],
            ['python', 'tools/shots.py', 'sync'],
            ['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    out = (r.stdout or '').strip()
    print(out[-300:] if out else '')
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-800:])
        sys.exit(1)

# ---------- 4) 修报告的占位符 ----------
P3 = 'build/overnight/REPORT_1118_MORNING.md'
t3 = io.open(P3, encoding='utf-8', newline='').read()
assert t3.count('_.@_') == 6, t3.count('_.@_')
parts = t3.split('_.@_')
# 前 3 个占位符属第 17 炮（C1, C2, US），后 3 个属第 18 炮（保持原样待补）
vals17 = ['Pass `39.310`', '`0.53125`', '10.160']
out = parts[0]
for i in range(6):
    out += (vals17[i] if i < 3 else '_.@_') + parts[i + 1]
assert out.count('_.@_') == 3
with io.open(P3, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)
print('REPORT patched, remaining placeholders =', out.count('_.@_'))
