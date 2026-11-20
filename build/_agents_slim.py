# -*- coding: utf-8 -*-
"""AGENTS.md 瘦身：把已作废的 §0.4 整段移到 build/overnight/ARCHIVE_1117_S04.md，留速览。"""
import io
import os

P = 'AGENTS.md'
AR = 'build/overnight/ARCHIVE_1117_S04.md'

t = open(P, encoding='utf-8', newline='').read()
assert t.count('\r\n') == 0
beg = t.index('### 0.4 夜间第 1 炮改成')
end = t.index('## 1. 开工顺序')
old = t[beg:end]
assert 6000 < len(old.encode('utf-8')), len(old.encode('utf-8'))
assert '这一天最贵的十条教训' in old

hdr = '''# 归档：AGENTS.md 旧 §0.4（2026-11-18 02:0x 移出，纯粹为腾出工作区指令预算）

> 本段在 `AGENTS.md` 里**已整体标记作废**（它建立在"v115 是合规实现"这个后来被推翻的前提上），
> 保留原文只为留痕。**不许据此发炮。** 仍在生效的内容已压缩成速览留在 `AGENTS.md` §0.4。

'''
os.makedirs('build/overnight', exist_ok=True)
with io.open(AR, 'w', encoding='utf-8', newline='\n') as f:
    f.write(hdr + old)
b = open(AR, 'rb').read()
assert b.count(b'\r\n') == 0

NEW = '''### 0.4 历史决定树（**已整体作废，全文见 [`build/overnight/ARCHIVE_1117_S04.md`](build/overnight/ARCHIVE_1117_S04.md)**）

那一节的四条论据全部建立在"`v115` 是合规实现"上，而 `refs/radius-research/tp2-root-cause.md` 证明它三处偏离题面，
且 2026-11-18 01:5x 的槽级分解（见本文顶部 🔵 块）表明 `v115` 的**覆盖率**本身就波动 ⇒ 那节的硬界与排序全部失地基。
**现行的出炮依据只看三处**：本文顶部 🔵 块（`u` vs `r` 分解）、`build/overnight/FIRE_1118.md` §4（预登记与分支）、`build/shotlog.tsv`（唯一台账）。
**下面 11 条教训仍然逐条有效，照旧遵守**：

1. **归因前先 `grep 'args_.seg'`**：门控变量写错的包，它的读数会被错记到另一个语义格上（v125/v134 就是这么被误记成"闭合窗"的）。
2. **`precision` 只有 `1.0` 是有效值**；中间值只能用来排除，不能证明方向；且用例 2 每炮重随机，跨炮排序不受保护。
3. **探针必须记账写对**：全空/全填探针跨枪互斥 67%，二者都不能跨枪进算式。这笔错账直接骗掉三炮（v128/v129/v130）。
4. **"洞落在 µs 级 ⇒ 我们能吃"至今没有被任何一次 Pass 证明**（已 Pass 的仍慢约 4×）。别把选题推演当成已达成的能力。
5. **官方族源码能给"作者意图"，不能当 oracle**：`cann/ops-gnn` 的 golden 与题面一致、与我们的最强读数冲突，只能靠一次 `1.0` 裁。
6. **官方族里同时存在两套扫描契约**（`radius_cpu` 全量扫 / `full_neighbors` 批标签交集）⇒ 用例 1 的 golden 是无 ptr 全量扫，用例 2 是第三套语义。
7. **坐标系只在"全量窗"这一格被否过**（`v191` = 0.45 且带 bug）⇒ "没打干净"≠"已否"。
8. **429 分两种**：`reason=cooldown` **也计入当日次数**；`reason=daily_limit` **不烧**。冷却宁可多等 5 秒，别赌。
9. **换算式的地基（分母）没被验证，就不许做绝对量换算**：先测刻度，再谈语义。
10. **一个改动里混两件事，读数就不可归因**——发炮前必须答得出"唯一变量是哪一行"。
11. **恒等式不是证据，巧合要先算概率**：引用一条读数前先问"它在**任何**竞争假设下是不是都成立"。

'''

t = t[:beg] + NEW + t[end:]
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(P, 'rb').read()
s = b.decode('utf-8')
assert b.count(b'\r\n') == 0
assert not [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('AGENTS.md %d B (%d < 65536: %s), %d lines' % (len(b), len(b), len(b) < 65536, s.count('\n')))
print('归档 %s %d B' % (AR, len(open(AR, 'rb').read())))
