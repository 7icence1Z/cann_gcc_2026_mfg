# -*- coding: utf-8 -*-
"""FACTS.md §62.14 -- cells-arm loop structure derived from three source lines."""
import io
import hashlib
import os

ROOT = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.abspath(os.path.join(ROOT, '..', '..', '..', 'FACTS.md'))

txt = io.open(FACTS, encoding='utf-8', newline='').read()
n_before = len(txt.encode('utf-8'))
assert n_before > 440000, 'read looks wrong: %d B' % n_before
assert len(txt) > 200000, 'decode looks wrong'
assert '## §62.14' not in txt, 'already appended'

BLOCK = '''
### §62.14 ★★★★★ cells 臂的循环结构，三行源码全解释（含两个插桩计数）

三个事实，全是读源码得来（`v940` 行号）：

| 行 | 原文 | 含义 |
|---|---|---|
| L1623 | `RadiusLoadPoint<DD,FP16>(a.y, epoch+u.rows.GetValue(first+q), …)` | **`a.y` 是查询坐标**，长度 `m` |
| L1494 / L1497 | `for (int st=0; st<length; st+=u.slab)` … `RadiusCellLoad<DD,FP16>(u, a.y, epoch+st, len)` | `RadiusCellRows` 在 **`length = a.m`（查询数）** 上滚动 ⇒ **装查询坐标** |
| L1634 / L1637 | `for (int st=0; st<a.n; st+=u.slab)` … `RadiusCellLoad<DD,FP16>(u, a.x, st, len)` | `RadiusCellGroup` 在 **`a.n`（点数）** 上滚动 ⇒ **装点坐标** |

调用点在 L1751–1763：`for (cell<nc)` 里 `for (epoch += 65536)` 里先 `RadiusCellRows` 再
`for (first=0; first<size; first+=512) RadiusCellGroup(...)`。**两者都在 `for (cell)` 内层。**

⇒ **每核的 `RadiusCellLoad` 次数只有两个式子**（`nq = nc/bn` = 每核格数）：

```
Rows  = nq * ceil(m / 2048)        装查询坐标
Group = nq * ceil(n / 2048)        装点坐标
```

| 格 | `nq` | `m` | `n` | `Rows` | `Group` | 插桩实测 |
|---|---|---|---|---|---|---|
| **c4** | 2 | 25 757 | ~20 480 | `2×13 = 26` | `2×10 = 20` | **26 / 20** ✓ |
| **c5** | 1 | ~5 100 | ~61 440 | `1×3 = 3` | `1×30 = 30` | **3 / 30** ✓ |

**两个格、两个式子、四个数全部对上。** ⇒ 从此这两族计数不需要插桩，直接从形状算。

**★★★ 由此得到 c5 的真正问题所在（这是今天最重要的一条）：**

`RadiusCellGroup` 在内层**把整份点集（61 440 点）装一遍、算一遍点到盒距离**，
而它服务的只是**一个格盒**——`nc = 40` 个等体积格之一，也就是**空间的 1/40**。

⇒ **c5 的 块② = 30 次装载 × 7 532 = 225 960 cycle/核 = 1 892 cycle/查询 = 机身 50.2%，
其中约 39/40 是在算「离这个盒很远」的点，掩码必然为假。**

而 L1634 的装载**没有任何格过滤**：盒过滤发生在 L1644–L1651（`Maxs/Mins` 夹取后的点到盒距离）
与 L1655（`dist ≤ r2` 掩码）——**是"先全装再筛"，不是"只装盒附近的点"。**

**⇒ 这就是 c4/c5 与榜首之间那道断层的物理位置。** 补上它的唯一办法是让 `RadiusCellGroup`
知道「本格盒附近有哪些点」，即一个**点→格 索引**（`LEADER_BUDGET_1126 §2.2` 早判它必要，本处给出精确的价）。

**代价上限（按 1/40 的盒内比例粗估，`[UNVERIFIED]`，盒表面积会抬回来）**：
c5 `块② 2 131 → ~200 cycle/查询`，机身 `3 771 → ~1 840`，`266.638 → ~130 µs`，单格 `22.76 → ~37`，**均分 +1.8**；
c4 `块②` 同族（`nc=80/每核 2 格，2 遍全扫 → 2 遍只扫盒附近`），`585 → ~505 µs`，**均分 +0.35**。

**⚠️ 这条不能和 `redund` 的 2× 混为一谈**（两者作用在不同对象上，谁都替代不了谁）：

| 机制 | 对象 | c4 | c5 | 值 |
|---|---|---|---|---|
| `redund` A 档：两格共用一次装载 | **查询坐标**（`Rows`，26→13） | 2× | **1×（无冗余）** | c4 +0.13 |
| 点→格索引：只装盒附近的点 | **点坐标**（`Group`） | ~20× | ~40× | c4 +0.35 / c5 +1.8 |

⇒ **`redund` 那条 2× 天生只在 c4 上成立（`nc=80 > bn=40`），而点→格索引在 c5 上收益更大（`nc=40` 但 `n` 大 3 倍）。**
两者的分母里必须分别写清"装的是查询还是点"——这是我今天第 7 次撞见同一个混淆形状。
'''

txt = txt.rstrip('\n') + '\n' + BLOCK
io.open(FACTS, 'w', encoding='utf-8', newline='\n').write(txt)
raw = open(FACTS, 'rb').read()
print('FACTS.md  %d -> %d B (+%d)  lines %d  CRLF=%d  ctrl=%d'
      % (n_before, len(raw), len(raw) - n_before, raw.count(b'\n'), raw.count(b'\r\n'),
         sum(1 for b in raw if b < 0x20 and b not in (9, 10))))
print('md5', hashlib.md5(raw).hexdigest().upper())
