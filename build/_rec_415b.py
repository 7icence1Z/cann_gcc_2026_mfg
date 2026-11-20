# -*- coding: utf-8 -*-
"""记第 8 炮 v203-equalbatch（03:32:45）：v203 的 NOTES 已有 '## 5. 提交记录' 占位，原位替换。"""
import io

SID = '6afcabdf6bd0f9be3745edcf'
C1T, C2, C2T = '57.002', '0.21875', '15.460'

p = 'ops/radius/v203-equalbatch/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
assert SID not in t
PH = '（待发；发后在此补 sid / 用例 1（Pass + µs）/ 用例 2（precision + µs）三要素）'
assert t.count(PH) == 1

NEW = (
    '**2026-11-18 03:32:45 已发（第 8 炮）。**\n\n'
    '| 项 | 值 |\n|---|---|\n'
    '| 变体 | `v203-equalbatch` |\n'
    '| sid | `%s` |\n'
    '| 用例 1 | **Pass `%s µs`** |\n'
    '| 用例 2 | **WA `precision = %s`**（`%d/160`）`%s µs` |\n'
    '| 用例 3–8 | `Skipped` |\n\n'
    '语义 = `closed-equalbatch-globalj`（闭窗 + **查询按 `By` 等分**落批 + 全局剔除 + 全局 `row1`）。\n'
    '门禁 `S6` 精确命中该格、`cell_diff` 12/12 `mism=0`；同一格的第二份独立实现 `v223-closedequal`\n'
    '（kernel `53D875B3`，本包 `152E64C4`）也是 `cell_diff` 0 差、且在判题可达输入上与本包输出完全相同\n'
    '⇒ **本读数可归因到"落批映射"这一维**，不是脏包读数。\n\n'
    '**读法（发炮前 §3 已登记）：`1.0` ⇒ 谜底解开；`0.17–0.22` ⇒ 闭窗池本身不是 golden 的池。**\n'
    '实测 `0.21875` 落在后者 ⇒ 与 `v202-faithful` 的 `0.16875` 一起，把"池 = 同 x 批闭窗"这一支关掉\n'
    '（推理与漏洞见 `build/overnight/FIRE_1118.md` §4.15b/§4.15c）。\n'
) % (SID, C1T, C2, round(float(C2) * 160), C2T)
t = t.replace(PH, NEW)
assert t.count('## 5. 提交记录') == 1
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
b = open(p, 'rb').read()
assert b.count(b'\r\n') == 0
assert not [c for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('v203 NOTES ->', len(b), 'B')
