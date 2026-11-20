# -*- coding: utf-8 -*-
"""把 README 里 11-16 / 11-17 的历史段落逐字移入 docs/archive/。"""
import io, os

SRC = 'README.md'
DST = 'docs/archive/README-历史段落-20261119.md'

t = io.open(SRC, encoding='utf-8', newline='').read()
assert '\r' not in t


def cut(start, end):
    """取 [start, end) 之间的原文，两端标记必须各只出现一次。"""
    assert t.count(start) == 1, ('start 出现次数', start[:40], t.count(start))
    assert t.count(end) == 1, ('end 出现次数', end[:40], t.count(end))
    i = t.index(start)
    j = t.index(end)
    assert i < j, (start[:30], end[:30])
    return t[i:j].rstrip('\n')


A = cut('### 0.1 以下为 2026-11-17 10:30 的原文',
        '## 1. 赛制与计分口径')
B = cut('## 4. 战场态势（2026-11-16 15:18',
        '## 5. 数据新鲜度与口径声明')
C = cut('## 5. 数据新鲜度与口径声明',
        '## 6. 下一步（2026-11-17 10:00 改排')
D = cut('## 6. 下一步（2026-11-17 10:00 改排',
        '## 7. 这个仓里没有的东西')

HEAD = """# README 历史段落存档（2026-11-19 移出）

> **为什么有这份文件**：主 [`README.md`](../../README.md) 在 2026-11-19 20:4x 按"只讲现状"重排，
> 把 11-16 选题期的榜单快照、11-17 的排期与新鲜度长表整段移到这里。
> **以下内容逐字保留原文，不再更新，也不许当作现状引用。**
> 现状只看 [`README.md`](../../README.md) §0、[`build/shotlog.tsv`](../../build/shotlog.tsv)、
> [`build/overnight/FIRE_1119.md`](../../build/overnight/FIRE_1119.md)。

**移出时间**：2026-11-19 20:4x。**移出时主 README 的炮数是 129 炮（用例 1–7 全 `precision = 1`，只剩用例 8 = `0.5`）**。
下文里所有"现状"字样说的都是 11-16 / 11-17 的现状。

---

## A. 2026-11-17 10:30 的现状原文

"""

MID_B = """
---

## B. 2026-11-16 15:18 的战场态势（16 题画像与选题判决）

"""

MID_C = """
---

## C. 数据新鲜度长表（2026-11-16 / 11-17 口径）

"""

MID_D = """
---

## D. 2026-11-17 10:00 的"下一步"排期

"""

TAIL = """
---

## E. 与上面四节的关系

- **选题结论仍然有效**：主攻 04 Radius 的判断（洞在 µs 级、榜单碎、两件必须分开立项的事）没有被 11-19 的读数推翻，
  只是"洞的位置"从"用例 2 语义"换成了"用例 8 语义"。
- **纪律条目仍然有效**：C 节与 D 节里的额度纪律、门控口径、`best` 模式红利、不许引用文档里的旧分数，都照旧执行
  （`AGENTS.md` 顶部是这些纪律的最新版）。
- **数字全部作废**：A/B/C/D 里的榜首分、`tbest`、倍数、炮数、额度余量都是当时的快照，**引用一律现场重拉**。
"""

out = HEAD + A + MID_B + B + MID_C + C + MID_D + D + TAIL
bad = [c for c in out if ord(c) < 0x20 and c not in '\n\t']
assert not bad, ['控制字符', bad[:5]]

os.makedirs(os.path.dirname(DST), exist_ok=True)
with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
    f.write(out)

for name, blk in (('A', A), ('B', B), ('C', C), ('D', D)):
    print('%s: %d 行 / %d 字节' % (name, blk.count('\n') + 1, len(blk.encode('utf-8'))))
print('存档写入 %s：%d 行 / %d 字节' % (DST, out.count('\n') + 1, len(out.encode('utf-8'))))
