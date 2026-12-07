# -*- coding: utf-8 -*-
"""在 _whynot15.py 的 4.8 之后追加 §4.9（query-tile 的机制可行性边界）。"""
import io

P = 'build/cb01/root/_whynot15.py'
s = io.open(P, encoding='utf-8', newline='').read()
lines = s.split('\n')

# 找到 4.8 块的末尾：下一个以 A(" 开头的行组里出现 '---' 或 '## '
anchor = None
for k, l in enumerate(lines):
    if '### 4.8 ' in l:
        anchor = k
        break
assert anchor is not None, 'no 4.8'
end = None
for k in range(anchor + 1, len(lines)):
    t = lines[k].strip()
    if t.startswith('A("## ') or t.startswith('A("---') or t.startswith('A("### '):
        end = k
        break
assert end is not None, 'no end after 4.8'

block = '''A("### 4.9 而 `+1.71` 那一列在机制上能站多远 —— 我查了一遍能不能「一次压实服务 `T` 条查询」")
A("")
A("§4.8 那张表最右列是价钱区间，不是承诺。**它能不能兑现，取决于 `F` 里有多少是「每查询一次 V→S」这种真的能摊的东西。**")
A("`AGENTS §0.1` 把 `F` 的形状点名了：")
A("")
A("> 「`GatherMask` 压实 → `rsvdCnt` 标量回读计数 → 逐命中标量取下标 ⇒ **每查询一次 V→S**」")
A("")
A("**⇒ 于是问题变成一个可以现在就判的机制问题：把 `T` 条查询铺成 query-major 的 `T·al` 条 lane，能不能只做一次压实？**")
A("")
A("**能，而且理由很短：** `CompareScalar` 的掩码是 LSB-first（`v653-bitscan` 已判题证实），`GatherMask` 按 lane 升序压实，")
A("所以 query-major 排布下**压实结果天然按查询分段连续**：查询 `0` 的命中全在段首，查询 `1` 的接着，依次下去。")
A("⇒ 一次 `CompareScalar` + 一次 `GatherMask` 就拿到全部 `T` 条查询的命中，**`rsvdCnt` 只读一次，而不是 `T` 次**。")
A("")
A("**⚠️ 但有一块摊不掉，必须写清楚：** 每查询自己的槽位基址 = 前 `t` 条查询命中数的**前缀和**。")
A("今天这件事免费（一次压缩一条查询，起点恒为 `t·k`）；铺成 tile 之后要按段求 `T` 个长度 ⇒ **每查询仍需一条 op**。")
A("⇒ 所以 `T` 条查询的「压实 + 分段」从 `T × ~7` 条 op 降到 `~7 + T × 1` 条。")
A("")
A(f"| `T` | 今天（`{_c4body:.0f}` 里 `Exact 511` + 每查询串行） | tile 后（`~7 + T` 条 op） | 诚实结论 |")
A("|---|---|---|---|")
A("| `4`（UB 上限） | `T × 7` | `7 + 4` ⇒ 比值 `0.39` | **`F` 摊不到 `1/4`，能摊到约 `0.4`** |")
A("")
A("**⇒ 所以 §4.8 的 `+1.71`（`F` 摊到 `1/4`）是上界里的上界；机制允许的诚实区间是「`Exact` 那一端 `+0.25` 到 `F` 摊 `0.4` 那一端」。**")
A(f"⇒ 摊 `0.4` 的情形：`{_c4body:.0f} → {_c4body*0.4+0:.0f}` 太重，按 §4.5 的分块只摊 `Exact + 压实 + 分段`（约 `1 016~1 144` 里的前两块）更实在：")
A(f"   `1638 → 1638 − 511×0.6 ≈ 1 331` ⇒ c4 `{584.988*1331/_c4body:.0f} µs` ⇒ 分 `{_sc4(1331):.2f}` ⇒ **均分 `+{(_sc4(1331)-17.40)/8:.2f}`**。")
A("")
A("**⇒ 这就是本节能给的最后一句实话：query-tile 在 c4 上一炮的预期值 `+0.25 ~ +0.55`，跨过发炮线的可能性存在但不保证，")
A("而它同时是唯一能把 `F` 的形状在真机上量出来的实验 —— 所以它的「诊断价值」高于「分数价值」，值得在拿到平台额度时优先用它。**")
A("")'''

new = lines[:end] + block.split('\n') + lines[end:]
io.open(P, 'w', encoding='utf-8', newline='').write('\n'.join(new))
print('EXIT=0 inserted at line', end + 1)
