# -*- coding: utf-8 -*-
"""记第 9 炮到 FIRE_1118.md §4.16（v222 最近K 被否）+ 台账回填。"""
import io
import subprocess
import sys

P = 'build/overnight/FIRE_1118.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert '### §4.16' not in t

sec = """
---

### §4.16 第 9 炮（`v222-wrapdistidx`，2026-11-18 04:02:45）：`precision = 0.21875` ⇒ **"最近 K"这一支再次被否**

| 项 | 值 |
|---|---|
| sid | `6afcb2e76bd0f9be374f7016` |
| 用例 1 | **Pass `61.048 µs`** |
| 用例 2 | **WA `0.21875`（`35/160`）`26.747 µs`** |
| 用例 3–8 | `Skipped` |
| 语义格 | `wrap-attrlocal-global-distidx`（门禁 `S6` 唯一命中；`cell_diff` 12/12 `mism=0`，第二近 217） |
| 唯一变量 | "选哪 K 个"：扫描序前 K → **按 `d2` 升序取最近 K，再按 `j` 升序落槽** |

**判决：`0.21875` ⇒ 最近 K 否掉。** 同一"池 = 全数组 + 起点 `ptr_x[b]` 环绕 + 同一剔除基准 + 同一 `row0/row1`"，
只把选择规则从"扫描序前 K"换成"最近 K"，读数从 `v218` 的 `0.7125` 掉到 `0.21875`。
题面 **L255**「按扫描序取前 K，**不按距离**」这一条在判题机上成立（今天第二次独立验证；第一次 `v195` 的 `0.325` 归因弱）。

**顺带省掉一炮**：`H_dist_order`（最近 K + 距离序发射）从队列删除——最近 K 的**集合**都已经被否，
距离序发射再对也到不了 1.0（`build/refsdeep/TRUNC_ORDER.md` 本来也给了"索引升序"的中等置信）。

**仍然活着的单一主线**：`(1+f₀)/2` 闭式 ⇒ 池、顺序、`row0/row1`、剔除、谓词都已经对，
**只差"每个查询的起点算对了没有"**（`f₀` = 起点算对的槽占比）。
⇒ 第 10 炮（≥ `04:32:45`）= **`v226-pxbatch`**：把落批从 `searchsorted(ptr_y)` 换成 **`upper_bound(ptr_x) - 1`**
（题面 **L254** 自己的括号原文写的就是 `ptr_x`），其余全部照抄 `v218`。详见 §4.17。

**台账**：`build/shotlog.tsv` 第 50 行（`v222-wrapdistidx`），`python tools/shots_verify.py` 见下。
"""

t2 = t.rstrip('\n') + '\n' + sec
with io.open(P, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2)
b = open(P, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('FIRE_1118.md ->', len(b), 'B')

for cmd in (['python', 'tools/shots.py', 'table', '--tsv', '--md'],
            ['python', 'tools/shots_verify.py']):
    r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    print('$', ' '.join(cmd), '->', r.returncode)
    print((r.stdout or '').strip()[-800:])
    if r.returncode != 0:
        print('STDERR', (r.stderr or '')[-600:])
        sys.exit(1)
