# -*- coding: utf-8 -*-
"""Append §4.81 (终局停炮) to FIRE_1119.md."""
import io

P = 'build/overnight/FIRE_1119.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
assert '## 4.81' not in t

ADD = '''
## 4.81 终局（2026-11-19 15:5x 用户决定）：**停炮，转结算**

用户判据（本文 §4.80 结论）：`row0` 的值表达式轴四格全打完、穷尽关闭；
剩下的唯一活口（槽↔查询对应 / 批结构）的全部候选差别只有 **8 槽/查询**，
而本仪器噪声垫 `±0.2`（= 64 元素）⇒ **再发炮也读不出来**。用户选择"停炮、做结算文档"。

- **额度**：本轮 19 炮（第 93–111 炮）用毕，**剩 31 不动**；日上限 50，节奏下限 10 min；
- **台账**：111 行三要素齐全（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 111 / 111`）；
- **结算文档**：[`SETTLE_1119.md`](SETTLE_1119.md) —— 分辨率定理（§3）、已闭轴全表（§2）、
  精确残量三出口（§4）、方法论产出（§5）、TP2 三条破局路（§6）、交接清单（§7）；
- **同步订正的两处**（都是"当时写错、后来钉死"的记录，不许删）：
  [`build/ut218/REPORT.md`](../ut218/REPORT.md) §6（剔除 bug 动不了已填槽的 `row0`；`1/160` 只给 `160 | D`）、
  [`ops/radius/v296-ptrxtail/NOTES.md`](../../ops/radius/v296-ptrxtail/NOTES.md) §5.3/§5.4
  （`v295`/`v296` 对"交换假设"零信息；`ptrok` 一行都没进过包）。

**留给接手的人一句话**：不要再发"预测差值 < 0.2"的炮；要动 TP2，先解决**仪器**（§6 三条路），
而不是再想一个语义格。
'''

io.open(P, 'w', encoding='utf-8', newline='\n').write(t.rstrip('\n') + '\n' + ADD)
print('FIRE ok', len(io.open(P, 'rb').read()))
