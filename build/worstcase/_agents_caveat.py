# -*- coding: utf-8 -*-
"""给 AGENTS §六 的"刻度从 host 侧拿"补一句硬限制：GetOutputShape 可能就是我们自己 InferShape 的产物。"""
import io

P = 'AGENTS.md'
t = io.open(P, encoding='utf-8', newline='').read()
OLD = '''> （`v210-statement/op_host/radius.cpp:71` 已有 `out.GetDim(1) == m*neighbors` 校验）。'''
NEW = '''> （`v210-statement/op_host/radius.cpp:71` 已有 `out.GetDim(1) == m*neighbors` 校验）。
> ⚠️ **但这条校验可能同义反复**：`GetOutputShape(0)` 若回的正是**本包 `InferShape` 自己推出来的形状**，
> 而 `InferShape` 又是从同一个属性 `neighbors` 算的 ⇒ 校验恒真、零信息。它只有在框架**按用例给定**输出形状时才咬得住。
> ⇒ 要么先在平台文档/大佬处确认"`out` 形状由谁定"，要么把这条当成**防御性修复**（让跨度与形状自洽），不要当测量。'''
assert t.count(OLD) == 1
t = t.replace(OLD, NEW)
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print(P, '->', len(t.encode('utf-8')), 'B')
