# -*- coding: utf-8 -*-
import io
P = 'build/cb01/root/_whynot15.py'
s = io.open(P, encoding='utf-8', newline='').read()

old1 = '''A(f"⇒ 摊 `0.4` 的情形：`{_c4body:.0f} → {_c4body*0.4+0:.0f}` 太重，按 §4.5 的分块只摊 `Exact + 压实 + 分段`（约 `1 016~1 144` 里的前两块）更实在：")'''
new1 = '''A(f"⇒ 不整机乘 `0.4`（那是把候选侧的账也乘进去了，错的）：只摊 §4.5 分块里可摊的 `Exact + 压实 + 分段`（`1 016~1 144` 的前两块）更实在：")'''
assert s.count(old1) == 1, ('old1', s.count(old1))
s = s.replace(old1, new1)

old2 = '''**⇒ 这就是本节能给的最后一句实话：query-tile 在 c4 上一炮的预期值 `+0.25 ~ +0.55`，跨过发炮线的可能性存在但不保证，'''
new2 = '''**⇒ 这就是本节能给的最后一句实话：query-tile 在 c4 上一炮的预期值 `+0.21 ~ +0.55`（下限 = 只摊 `Exact`，上限 = 压实与分段也摊掉），跨过发炮线的可能性存在但不保证，'''
assert s.count(old2) == 1, ('old2', s.count(old2))
s = s.replace(old2, new2)

io.open(P, 'w', encoding='utf-8', newline='').write(s)
print('EXIT=0 both replaced')
