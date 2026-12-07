# -*- coding: utf-8 -*-
"""把 v2356-b8probe 的判题读数追加进 NOTES.md（幂等）。"""
import hashlib
import io
import sys

P = 'ops/radius/v2356-b8probe/NOTES.md'
TEXT = '''
---

# 🔴 判决（判题机实测）：`nq = 10` **算错**，不是变慢

> **sid `6b118f8585ad43bbe069cb6f`**　2026-12-03T23:49:26　`status = Wrong Answer`

| 用例 | 结果 | µs | `precision_ratio` |
|---|---|---|---|
| **1** | **Wrong Answer** | 11.477 | **0.87875** |
| 2–8 | `Skipped` | — | 0 |

## 1. 这一发否掉了什么

**「少开块」这条路不是「负收益」，是「越界即错」。**
`v2356` 的内核与 `v2335-us4-fma` **逐字节相同**（`6c4387b2b496c7750af718932ce9b9d9`），
唯一变量是 host 里那 3 行把 c1 的 `blockDim` 19→8 ⇒ `nq = ceil(75/8) = 10`。
结果不是"慢了 4 µs"，而是**答案错**，且 `precision_ratio = 0.879`（不是 0）
⇒ 症状是「**部分查询被静默漏算**」，不是崩溃、不是全错。

⇒ 11.477 µs **不是速度数据点**（AGENTS §5 第 6 条：一个 WA 的时间不是速度数据点）。
这一发**没有**给出 `t0(8)`。**`t0(8)` 仍然没有判题机读数。**

## 2. `nq` 的安全边界（现有全部观测）

| 配置 | `nq` | 判题结果 |
|---|---|---|
| `v2335` c2（`B=14`）/ c8（`B=15`） | 3 | 8/8 Pass |
| `v2335` c1（`B=19`）/ c7（`B=20`） | 4 | 8/8 Pass |
| `v2334-us4-b16` c1（`bstar` 收到 `B=15`） | 5 | 8/8 Pass（c1 8.913 µs） |
| **`v2356` c1（`B=8`）** | **10** | **WA** |

⇒ **`nq ≤ 5` 安全，`nq = 10` 错。真实上界落在 `[6, 9]`。**

**这条同时把 kernel L2340–2343 那道闸判成"不充分"**：它只拦 `nq > 16`，
对 `nq = 10` 放行 ⇒ **它不是 `nq` 的正确性守卫。**

**⇒ 连带作废：** 此前把 `v2334` 的 `B=2/4` 读数（42.74 / 23.70 µs）当"小 B 灾难性"是**双重错误**——
那两点 `nq = 38 / 19` 已被 `nq > 16` 闸踢回标量链；而 `nq = 6…16` 这一段**根本还没被证明是对的**。

## 3. 连带作废的模型

- `body ≈ 0.547 µs/查询`（由旧反解表得出）**不可信**：反解用的那些 B 点，
  现在有一半落在"未被证明正确"或"已证错误"的 `nq` 区间里。
- 「`t0(B) = 0.76 + 0.104·B` 外推到判题机 `B=8`」**未取得任何支持**。

## 4. 下一步（已派 `nqbug`）

在 `v2335` 的 `RadiusSmallDirect<DD,FP16>` 里定位所有隐含 `nq` 上界，给出真行号与"越过它会发生什么"三类判决
（越界写 / 静默漏算 / 仅性能）。`precision_ratio = 0.879` 强烈指向**静默漏算**，
最可疑的是 `Tb = min(4, NBB/as)` 与 `tlm = min(nq, Tb)*as` 这一族"只处理前 `Tb` 条查询"的写法。
'''
t = io.open(P, encoding='utf-8', newline='').read()
if '6b118f8585ad43bbe069cb6f' in t:
    print('[skip] 判决已在 NOTES')
else:
    if '\r\n' in t:
        sys.exit('REFUSE CRLF')
    t = t.rstrip('\n') + '\n' + TEXT
    if '\ufffd' in t:
        sys.exit('REFUSE fffd')
    io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
    b = io.open(P, 'rb').read()
    print('[ok] %s -> %d B md5=%s crlf=%d' % (P, len(b), hashlib.md5(b).hexdigest(), b.count(b'\r\n')))
