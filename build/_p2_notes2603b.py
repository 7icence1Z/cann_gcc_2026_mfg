# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2603-globalscan2p/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
old = "- sid：**待填**\n"
new = (
    "- sid：**`6b14f85e85ad43bbe01bac42`**（2026-12-06，判题 Wrong Answer）\n"
    "- 逐格：**c1 WA prec=0.87875（87.083 µs）**、c2–c8 全部 Skipped、隐藏 9–15 Hidden ⇒ overall WA。\n"
    "- 判读（预登记 §6 第 4 行命中）：单批路径被重扫污染 ⇒ **用例 1 存在 `h < K` 的查询，且 golden 补 `(-1,-1)`**。\n"
    "  582 = 2 × 291 ⇒ 291 个新填槽在 row0/row1 双错，正是「golden 那两行是 -1」的签名。\n"
    "- 由此得出的修正包 = `v2604-seggold`（单批保留 `(-1,-1)`，只对 `seg` 重扫）。\n"
)
assert t.count(old) == 1
t = t.replace(old, new)
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
b = io.open(p, 'rb').read()
print('v2603 notes bytes', len(b), 'CR', b.count(b'\r'))
