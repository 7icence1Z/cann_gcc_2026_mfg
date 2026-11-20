# -*- coding: utf-8 -*-
"""§4.1 补两行实测对照：① v218 在同一驱动下的 S4/S6 读数；② 为什么 S4 对 v218 可容忍、对 v228 是硬 FAIL。"""
import io
import os

P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                 'ops', 'radius', 'v228-ycand', 'NOTES.md')
s = io.open(P, 'r', encoding='utf-8').read()

old = ('| S4 字面参考对拍 | **FAIL（预期）** | 本地字面参考按题面写"候选 = x"，本包故意改成 y ⇒ 1237/519 不一致。'
       '**这一条恰好证明改动真的生效了**：v218 在同一驱动下只差 64/519 |')
new = ('| S4 字面参考对拍 | **FAIL（预期）** | 本地字面参考按题面写"候选 = x"，本包故意改成 y ⇒ 1237/519 不一致。'
       '**这一条恰好证明改动真的生效了**：v218 在同一驱动下只差 **64/519**（实测，见下） |')
assert s.count(old) == 1
s = s.replace(old, new)

old2 = """**为什么这两个 FAIL 不是"包坏了"**："""
new2 = """**同一驱动下拿 v218 自己当被测包跑一遍（`build/_v228_10_v218s4.py` → `build/_v228_10_v218_s4.log`，逐字）**：

```
OK   [S6] 实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
OK   [S4] 本地字面参考分歧 64/519 项，但 kernel 已逐元素精确等于语义格 wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分） ⇒ 分歧源自参考内置的题面字面窗假设，不阻断；语义证据以 S6 为准
RESULT: PASS 可以提交
```

⇒ 两件事被钉死：
1. **S4 的 `64 vs 1237` 是同一驱动、同一 519 条用例、同一 `radius_ref.py` 下的对照** ⇒ 差额 `1173` 项全部来自"候选数组 x→y"这一个变量，不是脚手架漂移、不是并发污染；
2. **S4 的"可容忍"是有条件的**：`pre_submit.py` 只有在 **S6 命中某一格**时才把 S4 分歧判为"不阻断"（v218 正是如此）。
   v228 在矩阵里**没有对应的格** ⇒ S6 先 FAIL，S4 的分歧就自动升格成硬 FAIL。
   ⇒ 想让 v228 走通 S4/S6，只能去 `tools/radius_ref.py` 里**新增一格 y-候选语义**——那是用户明令禁止的改动。
   所以本包的"S4/S6 双 FAIL"是**矩阵覆盖不足**的直接后果，不是实现缺陷；补偿证据只能是 A/B/C（§4.5）。

**为什么这两个 FAIL 不是"包坏了"**："""
assert s.count(old2) == 1
s = s.replace(old2, new2)

assert '\r' not in s
ctrl = sorted({ord(c) for c in s if ord(c) < 0x20 and c not in '\n\t'})
assert not ctrl, ctrl
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('§4.1 已补对照；NOTES = %d B' % len(s.encode('utf-8')))
