# -*- coding: utf-8 -*-
"""v296 NOTES: rewrite §5.3 / §5.4 (retract the swap framing; drop `ptrok`)."""
import io

P = 'ops/radius/v296-ptrxtail/NOTES.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t
assert 'ptrok' in t

OLD_53_START = '### §5.3 三炮合起来的新假设：**`ptr_x` / `ptr_y` 在 kernel 里被交换**'
OLD_54_END = '''**若读 ≈0**：交换排除，下一发改问"`px` 里到底有没有元素等于 `n`"（线性找 `min{t: px[t] >= n}`，
索引范围由 `bx` 本身给出 ⇒ 不会越界），以分辨"数组更长/错位"与"根本不是这个数组"。
'''

i = t.index(OLD_53_START)
j = t.index(OLD_54_END) + len(OLD_54_END)
old = t[i:j]

NEW = '''### §5.3 ⚠️ **本节原文已订正（2026-11-21）**：`ptr_x` / `ptr_y` 交换假设 —— **对根因无效、作为修法不可验**

**原文的错**：本节原来把 `v294/v295/v296` 三发并列，说"两个数组的尾项同时对不上题面 L267"，
并由此提出"kernel 拿到的 `ptr_x` 其实是 `ptr_y`"。**这个并列是错的**：
三发测的全是**未交换**的那一组判据（`py[by] == m`、`px[bx] == n`）。若交换成立，
kernel 里的 `px` 是**行**数组，该测的是 `px[bx] == m`、`py[by] == n` ——
⇒ **`v295`/`v296` 对交换假设零信息，不是证据。** 原文"一个假设能同时解释三发"整句撤回。

**订正后的三条结论**：

1. **作为根因：死。** `row0` 的值 `i` 是**纯查询号**，正常路径里一次都不读 `px`/`py`
   （本包 `:269 yb`、`:274 xb/xe` 只喂给 `row1` 与扫描窗）。⇒ 交换与否**都不可能改变 `a ≈ 0.475`** 这个缺口。
   （第 111 炮 `i + xb − yb` 读 `0.0125` 也只说明"两套偏移差得很大"，与交换正交。）
2. **作为修法：不可验。** 一次一致的交换要在 6 个地方同时成立：`bx = Dim(0,ptr_x)−1`、`by = Dim(0,ptr_y)−1`
   （host 侧 tiling）、`yb = py[b]`、`xb = px[b]`、`xe = px[b+1]`、以及批定位循环 `while (py[b+1] <= i)`
   ——**后四处在 `RadiusRunRange` 内**。而"交换了"与"批定位塌成常数 `b`"在读数上**同构**
   （两者都让 `xb` 退化为一个固定值），⇒ 花一发额度也分不开，交换后修出来的包也无法证明修对了。
3. **只有一处正面信息留档**：`py[0] == 0` 至今没被单独否过（`v294` 的合取式只在尾项上失败）——
   但它在任何一支下都更可能是真的，不构成对交换的支持。

### §5.4 原文的 `ptrok` 从未实现（订正）

原文写"第 110 炮"要发一个两条件探针：

```
ptrok = probe && bx > 0 && by > 0 && px[bx] == m && py[by] == n
```

**这个式子一行都没进过任何包** —— 后来第 110 炮改成了 `v297-row0localx`（够 `row0` 的局部号那一格，
优先级更高），第 111 炮是 `v298-ptrxspace`。本包**实际发出**的判据是单条件的：

```cpp
// v296-ptrxtail/op_kernel/radius.cpp:254（本包真正编译进真机的那一行）
const bool pytrue = a.probe && (a.bx > 0) && (a.px[a.bx] == a.n);
```

⇒ 引用本包时**不许**说"两条件探针读到了 X"，读数 `0.025` 只对应 `px[bx] == n` 这一条。
`ptrok` 若哪天要发，只能作为"交换假设的检验"来登记，且必须同时承认 §5.3 第 2 条（不可验）。
'''

t2 = t.replace(old, NEW)
assert t2 != t and '交换假设有**两个必要条件**' not in t2 and '本节原文已订正' in t2
io.open(P, 'w', encoding='utf-8', newline='\n').write(t2)
print('v296 NOTES ok', len(t2), 'CR', t2.count('\r'))
