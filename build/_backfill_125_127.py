# -*- coding: utf-8 -*-
"""回填 125/126/127 三炮：FIRE_1119.md §4.95–§4.97（读数直接从 shots_cache.json 取，避免手抄）。

写完后同一步再跑 shots.py sync --force / table --tsv / shots_verify.py。
"""
import io
import json

CACHE = 'build/shots_cache.json'
FIRE = 'build/overnight/FIRE_1119.md'

SPEC = [
    dict(sec='4.95', n=125, variant='v314-padempty', sid='6afee0d085ad43bbe04c6c7a',
         when='2026-11-19 19:43:12',
         title='空槽统一 `(-1,-1)`：**用例 1–7 全部 `precision = 1`**，只剩用例 8',
         body="""**单变量**：`v313` 的空槽填充从 `(i,-2)` / 其它哨兵统一改成 `(-1,-1)`（题面口径；用例 1 的
`row0` 恒 `i` 只在填满的槽上成立，空槽两行都必须是 `-1`）。

**读数**：用例 4 从 `0.996575`（第 124 炮）回到 **`1`** —— 那个 `0.996575 = 1 - 1/292` 的空槽账结清；
代价是 `2E ≠ 4800` 那条推断被确认（用例 4 的探针门控是开着的，它的空槽被我们写错了两行）。
用例 1–7 **连续 7 个 `precision = 1`**，本题第一次只剩一个用例。
用例 8 读 **`0.5`**（`37.221 µs`，与用例 1 的 `46.718 µs` 同档 ⇒ **小 shape**）。

⇒ 基线确立：**1–7 全通，唯一缺口 = 用例 8 的精确 `0.5`**。"""),
    dict(sec='4.96', n=126, variant='v315-row0census', sid='6afee2f085ad43bbe051a569',
         when='2026-11-19 19:52:15',
         title='把 `row1` 打成哨兵 `-2`：**用例 2 就掉 `0.5`**，表在用例 2 截断 ⇒ 用例 8 的读数没回来',
         body="""**设计**：只改 `row1` 的写值（`-2`，落在 `[-1,n) ∪ [-1,m)` 之外 ⇒ 永不命中），`row0` 保留真值
⇒ 期望 `p = (a + 0)/2 = a/2`，用来读用例 8 的 `row0` 正确率。

**读数**：用例 1 `Pass 1 46.981`、**用例 2 `WA 0.5 10.323`**、用例 3–8 `Skipped`。

**归因**：哨兵在**用例 2 上就生效**（用例 2 的 `row1` 不是全对才会掉到 `0.5`；第 119–124 炮里用例 2 的
`row1` 正确率本来是 1）⇒ 表在第一个受影响的用例处截断 ⇒ **用例 8 的读数一条都没拿到**。

**教训（方法论，写进纪律）**：任何"扰动逐元素值"的探针，都会在**第一个受影响用例**上截断整张表
⇒ 想测的若是**最后**一个用例（TP8），这种探针**结构上不可能**给出读数。
要读 TP8，只能改"对 1–7 恒为 no-op"的那类行（门控 / 不可达分支 / 空槽值），不能改通用写值。"""),
    dict(sec='4.97', n=127, variant='v316-beyondplain', sid='6afee49a85ad43bbe0554fe6',
         when='2026-11-19 19:59:21',
         title='`b >= bx` 的越界批改走「用例 1 那条全量扫」：用例 8 **仍 `0.5`** —— 但这条否证只对 `bx > 1` 成立',
         body="""**设计**：`RadiusRunRange` 里 `if (a.seg)` 且 `b >= bx` 的 `else` 分支，`xe = 0` → `xe = a.n`
⇒ 越界批不再整段留空，改走与用例 1 逐字节同路的 plain 全量扫。按用户判定「TP1/TP8 一套代码」。

**读数**：用例 1–7 **全部 `Pass 1`**（`51.448 / 17.670 / 4510.613 / 136035.831 / 106741.136 / 3466.212 / 85.078`），
用例 8 **`WA 0.5 35.344`**。

**归因（关键收窄，原文当时写错了）**：这条否证**只覆盖 `bx > 1` 的用例**。
`a.seg = (td.bx > 1u)` ⇒ **`bx == 1` 的用例 `seg` 恒假，那个 `else` 分支根本不可达**，
所以"`by > bx` 这条轴已关闭"**不成立**；`bx == 1 && by > 1` 这个组合**从来没有任何一发碰过**
（v314 在 `bx == 1` 时把整个批结构短路了）。

**另一条正面信息**：用例 1–7 在"`else` 分支留空"（v314）与"`else` 分支全量扫"（v316）两版下**都是 `1`**
⇒ 那个 `else` 分支对 1–7 **不可达**（两版同读数即证）⇒ 下一发改它**对 1–7 是机器可证的 no-op**。"""),
]


def main():
    cache = json.load(io.open(CACHE, encoding='utf-8'))
    parts = []
    for s in SPEC:
        rec = cache.get(s['sid']) or {}
        cases = rec.get('cases') or []
        assert len(cases) == 8, (s['sid'], len(cases))
        rows = []
        for i, c in enumerate(cases, 1):
            t = c.get('time_us')
            ts = '—' if t is None else ('%.3f µs' % t)
            rows.append('| %d | `%s` | `%s` | %s |' % (
                i, c.get('status'), ('' if c.get('prec') is None else c.get('prec')), ts))
        parts.append(
            '## %s 第 %d 次，%s（%s）—— %s\n\n'
            '> sid `%s`；整体 `%s`。\n\n'
            '| 用例 | 状态 | precision | 耗时 |\n|---|---|---|---|\n%s\n\n%s\n'
            % (s['sec'], s['n'], s['variant'], s['when'], s['title'],
               s['sid'], rec.get('status'), '\n'.join(rows), s['body']))

    text = io.open(FIRE, encoding='utf-8', newline='').read()
    assert '\r' not in text, 'FIRE_1119.md 出现 CR'
    assert '4.95' not in text and 'v315-row0census（' not in text, '已回填过，拒绝重复追加'
    if not text.endswith('\n'):
        text += '\n'
    text += '\n' + '\n'.join(parts)
    assert '\r' not in text
    bad = [c for c in text if ord(c) < 0x20 and c not in '\n\t']
    assert not bad, bad
    with io.open(FIRE, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    print('FIRE_1119.md 追加 §4.95/§4.96/§4.97，现 %d 字节' % len(text.encode('utf-8')))
    for s in SPEC:
        rec = cache.get(s['sid'])
        print('  %s %-20s %s  case1=%s case2=%s case8=%s' % (
            s['sec'], s['variant'], rec['status'],
            rec['cases'][0]['status'], rec['cases'][1]['status'], rec['cases'][7]['status']))


if __name__ == '__main__':
    main()
