# -*- coding: utf-8 -*-
"""记第 9 炮 v222-wrapdistidx（04:02:45）+ FIRE_1118.md §4.16。"""
import io

SID = '6afcb2e76bd0f9be374f7016'
C1T, C2, C2T = '61.048', '0.21875', '26.747'

p = 'ops/radius/v222-wrapdistidx/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert SID not in t
assert '## §5' not in t
extra = (
    '\n## §5 提交读数（三要素，2026-11-18 04:02:45 发射）\n\n'
    '| 项 | 值 |\n|---|---|\n'
    '| 变体 | `v222-wrapdistidx` |\n'
    '| sid | `%s` |\n'
    '| 用例 1 | **Pass `%s µs`** |\n'
    '| 用例 2 | **WA `precision = %s`**（`%d/160`）`%s µs` |\n'
    '| 用例 3–8 | `Skipped` |\n\n'
    '语义 = `wrap-attrlocal-global-distidx`（环绕池 = 全数组 + 顺序从 `ptr_x[b]` 起 + **按 `d2` 取最近 K** + 再按 `j` 升序落槽）。\n'
    '门禁 `S6` 唯一命中该格、`cell_diff` 12/12 `mism=0`（第二近 217，差距极大）⇒ 读数可归因到"选哪 K 个"这一维。\n\n'
    '**判决：`0.21875` ⇒ "最近 K"这一支否掉。**\n'
    '同池（都是全数组）、同起点（都从 `ptr_x[b]` 起）、同剔除基准下，只把"按扫描序取前 K"换成"按距离取最近 K"，'
    '读数从 `v218` 的 `0.7125` 掉到 `0.21875`。**题面 L255「按扫描序取前 K，不按距离」在判题机上成立**，'
    '这一条今天第二次被独立验证（第一次是 `v195` 的 `0.325`，但那次覆盖不足、归因弱）。\n'
    '⚠️ 纪律 2：两个读数来自不同 shape，不能相减；这里只用"量级"（`0.22` vs `0.71`）+ 单变量唯一性。\n'
) % (SID, C1T, C2, round(float(C2) * 160), C2T)
t2 = t.rstrip('\n') + '\n' + extra
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t2)
b = open(p, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v222 NOTES ->', len(b), 'B')
