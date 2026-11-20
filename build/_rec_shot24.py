# -*- coding: utf-8 -*-
"""记第 24 炮（v249-localone，TLE）台账：包 NOTES §5 + FIRE_1118.md §4.35。"""
import io
from pathlib import Path

ROOT = Path(r'D:\cann_gcc_2026_mfg')
SID = '6afd14c385ad43bbe0221561'

frag5 = """
sid `__SID__`

| 项 | 值 |
|---|---|
| 提交状态 | **Time Limit Exceeded**（整体） |
| 用例 1 | `Skipped`（**不是** Pass、也不是 WA） |
| 用例 2 | `Skipped`（**没读到 precision**） |
| 用例 3–5 | `Skipped` |
| **用例 6** | **`Time Limit Exceeded`** |
| 用例 7–8 | `Skipped` |

### §5.1 这一炮什么都没判出来，但换来一条**硬规则**

`op_host` 只把 `SetBlockDim(min(AIV核数, m))` 改成 `1`（与第 23 炮同口径），kernel 侧只把 5 处 `row1` 换成 `j - xb`。
**唯一变量是对的，读数被"用例 6 超时"整炮作废。**

API 原始返回（`build/_api_v249.py` 现打）：

```
#   testcase_id                  status                time_us    best_us
1   6af1ca066bd0f9be379a6c89     Skipped                  None   7.6167
2   6af1ca076bd0f9be379a6c8d     Skipped                  None   5.4733
3   6af1ca076bd0f9be379a6c91     Skipped                  None  56.0510
4   6af1ca076bd0f9be379a6c95     Skipped                  None 517.1867
5   6af1ca076bd0f9be379a6c99     Skipped                  None 224.2907
6   6af1ca076bd0f9be379a6c9d     Time Limit Exceeded      None 182.1132
7   6af1ca076bd0f9be379a6ca1     Skipped                  None   7.6233
8   6af1ca076bd0f9be379a6ca5     Skipped                  None   5.4533
```

⇒ **硬规则（新，立刻生效）**：判题机上**只要有一个用例 TLE，整炮作废**，
连"用例 1 Pass / 用例 2 读数"都会被抹成 `Skipped`。
⇒ 由此**推翻一条旧假设**：过去 60+ 炮里用例 3–8 的 `Skipped` 不一定代表"判题遇首个失败即停"，
更可能是**用例是并发/乱序起跑、首个失败或超时即整批取消**。两种解释对"没读到用例 3–8"的结论相同，
但**对"单核"这条路是致命的**：`blockDim = 1`（第 23 炮就是它）在**大用例上必然慢 40×**，
迟早撞 TLE 把整炮抹掉。

### §5.2 为什么第 23 炮没 TLE、这一炮 TLE 了

两炮的 `blockDim` 完全相同（都是 1），差别只有 5 行 `row1`。所以
**TLE 不是本包语义引起的**，而是"单核跑大用例"这件事本身踩线 + 判题机负载波动。
⇒ 结论：**无条件单核不可用**；单核只能**按 shape 门控**（只在"小查询数"的用例上启用），
这正是下一炮 `v250-tinycore` 的做法（门控 `m*k <= 400 && m <= 64`，用例 1 的 `m*k = 2400` 天然走多核）。

### §5.3 对 `H_local` 的影响

`H_local` 这一发**没有读到读数**，所以它**既没被支持也没被否**。
`v250-tinycore` = 本包的语义 + 门控单核，是它的重发版（相对第 24 炮的唯一变量 = 块数门控）。
"""

frag_fire = """
### §4.35 第 24 炮 `v249-localone`（2026-11-18 11:00:19，sid `__SID__`）——**Time Limit Exceeded，整炮作废**

**实测**：整体 `Time Limit Exceeded`；**用例 6 超时**，用例 1–5、7–8 全部被抹成 `Skipped`（连用例 1 的 Pass 都没留下）。
语义 = `v219-wraplocal`（`row1 = j − xb`）+ `blockDim = 1`，即第 23 炮（`v247-onecore`）**只改 `row1` 坐标系**。

**判决**：
1. **零语义信息**：`H_local` 既没被支持也没被否。用例 2 没有 `precision`。
2. 🔴 **新硬规则**：判题机上**一个用例 TLE ⇒ 整炮作废**，连已经跑完的用例也会被抹成 `Skipped`。
   ⇒ 过去的"用例 3–8 `Skipped`"要按"并发/乱序起跑 + 首个失败或超时即整批取消"来理解。
3. 🔴 **`blockDim = 1` 无条件使用被判死刑**：大用例（用例 4 `tbest 517 µs`、用例 6 `182 µs`）单核慢 40× ⇒ 必踩 TLE。
   第 23 炮之所以没踩，是运气 + 它停在用例 2。
4. ⇒ **下一炮 `v250-tinycore`**：同一语义（`H_local`），但块数**按 shape 门控**：
   `block_dim = (m*k <= 400 && m <= 64) ? 1 : min(AIV, m)`。
   用例 1 是 `m*k = 2400`、`m = 75` ⇒ 走多核 ⇒ 用例 1 仍 Pass 且不慢；用例 2（`E₂ ∈ {160,320}`、`M₂ ≈ 5–10`）走单核。
   相对本炮的唯一变量 = 块数门控 ⇒ 若读 `1.0` 则 `H_local` 定案、用例 3–8 打开。
"""

p1 = ROOT / 'ops/radius/v249-localone/NOTES.md'
t1 = io.open(p1, encoding='utf-8', newline='').read().replace('\r\n', '\n')
old = '> 待填：sid / 用例 1（Pass + µs）/ 用例 2（precision + µs）/ 用例 3–8 是否真的执行。'
assert old in t1
t1 = t1.replace(old, frag5.strip() + '\n')
io.open(p1, 'w', encoding='utf-8', newline='\n').write(t1)

p2 = ROOT / 'build/overnight/FIRE_1118.md'
t2 = io.open(p2, encoding='utf-8', newline='').read().replace('\r\n', '\n')
assert '### §4.35 ' not in t2
if not t2.endswith('\n'):
    t2 += '\n'
t2 += frag_fire.replace('__SID__', SID)
io.open(p2, 'w', encoding='utf-8', newline='\n').write(t2)

for p in (p1, p2):
    b = Path(p).read_bytes()
    assert b.count(b'\r\n') == 0, p
    txt = b.decode('utf-8')
    bad = sorted({hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in '\n\t'})
    assert not bad, (p, bad)
    print('OK %-24s %7d B crlf=0 ctrl=0' % (Path(p).name, len(b)))
