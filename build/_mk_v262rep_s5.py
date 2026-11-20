# -*- coding: utf-8 -*-
"""把 v262-q2rep 的真门禁输出填进 NOTES.md §5，并登记"< vs <= 本地不可分"这条副产物。"""
import io

P = 'ops/radius/v262-q2rep/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()

OLD = '''## §5 门禁

```
待填
```
'''
NEW = '''## §5 门禁

```
  OK   [S1] pack_gate PASS（--strict-warn）
  OK   [S2] 8 文件齐备，合计 26104 B
  OK   [S3] 相对 v12 变化 3 个文件: .../NOTES.md", .../README.md", op_kernel/radius.cpp"
  OK   [S6] 实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
  OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分） ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

> **副产物（很值钱，别漏）**：S6 报"实现语义 = `wrap-attrlocal-global-scan` **与** `...-lt` 两格等价"。
> `-lt` 就是边界判据换成 `<` 的那一格 ⇒ **本地语料上 `<` 与 `<=` 逐元素完全相同**（零反例）。
> 即：题面 `d2 <= r*r` 与 `d2 < r*r` 的差别在本地 519 条上**不可见**（坐标是连续浮点，`d2` 恰好等于 `r*r` 的样本一个都没抽到）。
> ⇒ 这条差异**不是**用例 2 分数缺口的候选解释，也**不是**抽签敏感源。正式量化见 `build/drawaudit/REPORT.md`。
'''
assert t.count(OLD) == 1
t = t.replace(OLD, NEW)
ctrl = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print(P, '->', len(t.encode('utf-8')), 'B')
