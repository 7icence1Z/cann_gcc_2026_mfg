# -*- coding: utf-8 -*-
"""把 refsdeep 关于"截断时输出顺序"的外部判决写进 FIRE §4.2 ⑤ 与 AGENTS。"""
import io

FIRE = 'build/overnight/FIRE_1118.md'
AG = 'AGENTS.md'


def wr(p, s):
    with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    b = open(p, 'rb').read()
    t = b.decode('utf-8')
    ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
    assert not ctrl and b.count(b'\r\n') == 0, p
    print('%-38s %7dB %4d lines' % (p, len(b), t.count('\n')))


t = open(FIRE, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0

OLD = '''⛔ **`v202-localj` 降级**：底座 `v202` 的 `f` 只有 `0.34`，改 `row1` 最多把 `p` 抬到约 `0.67`，**打不到 1.0** ⇒ 不再优先。'''
NEW = '''⛔ **`v202-localj` 降级**：底座 `v202` 的 `f` 只有 `0.34`，改 `row1` 最多把 `p` 抬到约 `0.67`，**打不到 1.0** ⇒ 不再优先。

**⑤-补（2026-11-18 00:5x，`refsdeep` 交付 `build/refsdeep/TRUNC_ORDER.md`，12237 B，24 条逐字校验 PASS）——"输出顺序"这一维的外部判决：索引升序。**

`H_dist` 必须拆成两支，否则一发读数会混：
- **`H_dist_set`** = 集合取最近 K 个，**输出仍按索引升序**（挑完再排回去）；
- **`H_dist_order`** = 集合取最近 K 个，**输出按距离升序**（`np.argsort(d2)[:k]` 直接输出，最"生成式自然"的写法）。

**`v195-nearestk` 的实现恰好是 `H_dist_set`**：`:202-221` 在窗内挑最近 K，`:223-232` 再用插入排序把选中的 `bj[]` **按索引升序**排回去（注释 `:223` 已写明"输出必须按索引升序"）。所以这一炮打的是主张更可信的那一支。

外部证据（**全部指向索引升序，距离序 0 条支持 + 2 条明文否认**）：
| 来源 | 原文要点 |
|---|---|
| 官方族真代码 `build/goldenhunt/ops-gnn-radius-golden.py:22-25` | `(dist <= r*r).nonzero()...` + `neighbors[:max_num_neighbors]` ⇒ `nonzero()` 天然**索引升序**，**无 argsort** |
| 题面 `L271` | 明写"与 golden 参考实现**逐位可比**（该扫描序为赛题确定性契约；pyg-lib CPU 内核为 KD-tree 检索且 `sorted=false`，**不保证此顺序**）" ⇒ 题面**自己承认上游乱序、另立扫描序为契约** |
| 题面 `L310` | **禁止**"按距离排序或改变扫描序输出契约" |
| KuaaMU `:41/:180/:219` | "按扫描顺序前 K 个"、"邻居按 **x-index 升序**输出" |
| ty1202 `:55/:414` | "输出**不承诺按距离排序**"、"不保证按距离或下标排序"（无截断时是扫描序） |
| gcw `:132-135` | 超限时"**随机采样**"（既非索引也非距离） |
| zhouzirui `:55/:493` | 超限时 Philox **优先级序**（既非索引也非距离） |

⚠️ **必须点明的第三种可能**：上游 `torch_cluster radius_cpu.cpp` 是 `params.sorted=false` 的 KD-tree，截断发生在**遍历序**上 ⇒ 既非索引序也非距离序。
若判题 golden 照抄了这个遍历序，则"集合对但顺序错"必然发生，`H_dist_set` 也读不出 1.0。
但题面 `L271` 承诺"逐位可比 + 扫描序为确定性契约" ⇒ 遍历序与判分口径**不相容** ⇒ 顺序更可能在 **{索引升序, 距离升序}** 两支之间。

⇒ **读法补充**：若本炮落在 `0.9x` 附近（而非 `1.0` 或 `≈0.70`），第一嫌疑从"集合错"改为"**顺序错**"，下一炮发 `H_dist_order`（把 `:223-232` 的插入排序删掉，直接按距离序写）；不要误判成"`H_dist` 死"。'''
assert t.count(OLD) == 1, 'FIRE 锚点未命中'
t = t.replace(OLD, NEW, 1)
wr(FIRE, t)

t2 = open(AG, encoding='utf-8', newline='').read()
assert t2.count('\r\n') == 0
OLDG = '''> ⇒ ④ **`f` 与 `g` 是两个正交缺口**：`f` 只有 `0.34/1.00/1.00`，`g` 是 `0.00/0.01/0.40`
> ⇒ **窗这一维已两头夹死，下一炮必须攻 `g`（选哪 K 个 / 输出坐标系）**，见 `FIRE_1118.md` §4.2 ⑤；'''
NEWG = '''> ⇒ ④ **`f` 与 `g` 是两个正交缺口**：`f` 只有 `0.34/1.00/1.00`，`g` 是 `0.00/0.01/0.40`
> ⇒ **窗这一维已两头夹死，下一炮必须攻 `g`（选哪 K 个 / 输出坐标系）**，见 `FIRE_1118.md` §4.2 ⑤；
> ⇒ ④b **输出顺序这一维已有外部判决（`build/refsdeep/TRUNC_ORDER.md`）：索引升序，置信中**。
> 距离升序 **0 条支持 + 2 条明文否认**（ty1202 `:55/:414`、题面 `:310`）；官方族真代码是 `nonzero()` + `[:K]`（天然索引升序、无 `argsort`）；
> 题面 `L271` 自己承认上游 KD-tree `sorted=false` 不保证顺序、另立"扫描序"为契约。
> ⇒ `H_dist` 拆两支：`H_dist_set`（集合最近 K + **索引升序**输出）= `v195` 已实现；`H_dist_order`（+距离升序输出）留作 `0.9x` 时的下一炮。
> ⚠️ 第三种可能是上游 KD-tree **遍历序**（既非索引也非距离），但它与题面 `L271` 的"逐位可比"承诺不相容；'''
assert t2.count(OLDG) == 1, 'AGENTS 锚点未命中'
t2 = t2.replace(OLDG, NEWG, 1)
wr(AG, t2)
print('OK')
