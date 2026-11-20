# -*- coding: utf-8 -*-
"""FIRE_1118.md 追加 §4.12：S4（输出顺序）家族 + 结构性引理 + scanidx 仪器变更。发射前写。"""
import io

F = 'build/overnight/FIRE_1118.md'
t = open(F, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
assert '## 4.12' not in t

SEC = r"""
## 4.12 发射前补一条我差点漏掉的故事 **S4（输出顺序）**，以及它为什么**不能**被 `0.7125` 直接否掉

`0.7125` 之后只剩 S3 / S2 两条我在 §4.10 写下的故事，其实是**三条**。第三条：

> **S4 = 选区已经全对，只是"一个查询的 K 个命中落到 K 个槽里的顺序"不同**：golden 把这 K 个**按 `j` 升序**写入，
> 我们按**扫描序**写入。`0.7125` 的 `r ≈ 0.42` 由"跨环绕点的查询"贡献。

**结构性引理（决定 S4 的先验，必须算清楚）**：`v218` 的环绕序是
`px[b], px[b]+1, …, n−1, 0, 1, …, px[b]−1`，它**本身就是升序，直到跨过环绕点**。
于是"再按 `j` 排一次序"**只在跨越环绕点的查询上有区别** ⇒ 记 `w` = "在 `[px[b], n)` 里命中数 < K 的查询占比"，则
> **S4 ⇒ `r = 1 − w`**（不跨界的查询排序是恒等操作，我们的输出本来就对）。

代入 `r ≈ 0.42` ⇒ 需要 **`w ≈ 0.58`**：超过一半的查询在 `[px[b], n)` 里凑不满 K 个命中、必须靠环绕尾段补齐。
**这个数不是不可能**——`v115`（后缀窗）21 炮的 `u/E` 在 **0.56–0.99** 之间波动，若把它读成"后缀漏掉的槽占比"，
`w` 正好就在 `0.44` 量级。⇒ **S4 与 `0.7125` 相容，不能像 `v169` 那样被直接排除。**

**本地实测（`build/_lead_scanidx_check.py`，seed 1–40、`bx = by = 2`、`k = 6`、`r = 0.6`、`jframe ∈ {global, local}`）**：

```
查询数(参与统计)        = 1840
row0 不一致的用例数     = 0      (必须 0)
填充数不一致            = 0      (必须 0)
命中集合不一致          = 0      (必须 0)
scanidx 输出非升序      = 0      (必须 0)
两格槽内顺序不同的查询  = 52     (只有 2.8%)
两格槽内顺序相同的查询  = 1788
```

⇒ `w` 在**这组本地 shape 上只有 2.8%**（命中稠密、几乎不跨界）。判题机的用例 2 若命中更稀，`w` 会显著更大
⇒ **正是"`w` 到底是 2.8% 还是 58%"这件事决定 S4 生死，而它只能由判题机回答**。
⇒ 结论：**S4 先验低于 S3，但绝不能被 `0.7125` 这一个数否掉**；它必须有一发对照，否则今晚的结论链是漏的。

### 4.12a 仪器变更（第二次，也是今晚最后一次改 `tools/radius_ref.py`）

`md5 e7134eab… → 3a8af7ea…`（01:5x，`wrap` 两格）→ **`3a8af7ea… → 16fe0329…`**（02:1x，本格）：

| 项 | 内容 |
|---|---|
| 新 `order` 值 | `'scanidx'` = **扫描序取前 K，输出前 `np.sort` 升序**（与既有 `'distidx'` 同一机制，只是选择不动） |
| 新格（2 个） | `wrap-attrlocal-global-scanidx`、`wrap-attrlocal-local-scanidx`（`MATRIX` 由 52 → **54** 格） |
| 改动面 | ① 头部 docstring 两行；② `ORDERS` 加一项；③ `golden():468` 与 `_golden_bruteforce():552` 的"输出前排序"条件从 `('distidx')` 扩到 `('distidx','scanidx')`；④ `_build_matrix()` 新增一对格。**已有格的 `order` 永远不等于 `'scanidx'` ⇒ 逐位不可能变。** |
| 回归 | ① `python tools/radius_ref.py --selftest` **25/25 PASS**；② 矩阵轴覆盖断言（`set(ORDERS)`）通过，`MATRIX = 54`；③ 新格性质独立核对（上面那张本地表，`row0` / 填充数 / 命中集合 / 升序 四个断言全 0 违例，且**与 `scan` 格真的不同**，52 > 0） |
| 尚未做 | 真 kernel 侧回归（`cell_diff` 对 `v218`/`v219`/`v115` 三包仍应 0 差）——等 `v221` 建完一起跑，避免并发污染 `build/radius_io.exe`（纪律 8.3） |

**对照炮 `v221-wrapsorted`**（在建）：`v218` + 只改"K 个命中写入槽位前按 `j` 升序重排"，语义格 `wrap-attrlocal-global-scanidx`。
它是 S4 的**单变量判决炮**；若 `v219` 已经在 `1.0` 收工，它就不发（省钱），只作为 S3 被否时的下一发。
⚠️ 一处必须说死的语义细节：**截断先于排序**（先按环绕序取前 K，再把这 K 个排成升序），不是"先排序再取前 K"——
在环绕序下这两件事不同（后者等价于 `v169` 的选区）。
"""

marker = '\n## 5'
i = t.index(marker)
t = t[:i] + SEC + t[i:]
with io.open(F, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(F, 'rb').read()
assert b.count(b'\r\n') == 0
s = b.decode('utf-8')
assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md', len(b), 'B', s.count('\n'), 'lines')
