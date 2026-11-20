# -*- coding: utf-8 -*-
"""把 NOTES 的 A 组块换成加了 A9（尾批全空）之后的逐字原文，并修掉所有"8/8""A7 是尾批"的口径。"""
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'build', '_v228_04_ab.log')
NOTES = os.path.join(ROOT, 'ops', 'radius', 'v228-ycand', 'NOTES.md')

LOG_TXT = io.open(LOG, 'r', encoding='utf-8').read()
assert '\r' not in LOG_TXT
lines = LOG_TXT.split('\n')
a0 = next(i for i, l in enumerate(lines) if l.startswith('---- A：'))
a1 = next(i for i, l in enumerate(lines) if l.startswith('[A] 逐字节相同'))
A_BLOCK = '\n'.join(lines[a0:a1 + 1])

notes = io.open(NOTES, 'r', encoding='utf-8').read()

# ---- 1) 换掉 §4.5 的 A 组 fenced block ----
i = notes.index('case              bx  by  D   k    n    m      r | same(bytes)')
j = notes.index('[A] 逐字节相同 8/8；且两边各自 = 老格 wrap-attrlocal-global-scan（0 差）')
j += len('[A] 逐字节相同 8/8；且两边各自 = 老格 wrap-attrlocal-global-scan（0 差）')
notes = notes[:i] + A_BLOCK + notes[j:]

# ---- 2) 口径修正：A 组现在是 9 组，A7 是中段空批，A9 才是尾批全空 ----
reps = [
    ('这条推导不是纸面话术：§4.5 的 A 组用真 kernel 对拍了 8 组 `x == y` 的形态，\n'
     '**8/8 逐字节相同**，其中包含 `bx=by=1`、`bx=by=3`、`K > n`、`r=0`、`fp16`、\n'
     '`ptr_x[b] == m`（尾部空 batch，A7）与稀疏（A5）。',
     '这条推导不是纸面话术：§4.5 的 A 组用真 kernel 对拍了 **9** 组 `x == y` 的形态，\n'
     '**9/9 逐字节相同**，其中包含 `bx=by=1`（A1）、`bx=by=3`（A2）、`K > n`（A3）、`r=0`（A4）、\n'
     '`fp16`（A6）、稀疏（A5）、**中段空批**（A7，`_force_empty` 把空批散布在批 0/批 2 ⇒ `ptr_x[b] == ptr_x[b+1]`）\n'
     '与 **尾批全空**（A9，手造 `ptr_x = [0, 40, 40]`、`ptr_y = [0, 20, 40]` ⇒ `ptr_x[1] == n == m`，\n'
     '就是上表第 3 行的形态：v218 扫 `[40,40)+[0,40)`、v228 扫 `[0,40)`，殊途同归）。'),
    ('* `x == y` 逐点相同（§1.1 三种情形）⇒ 逐字节相同，A 组 8/8 实测。',
     '* `x == y` 逐点相同（§1.1 三种情形）⇒ 逐字节相同，A 组 9/9 实测（含尾批全空的 A9）。'),
    ('   A 组 8 组含 `ignore_same=True` 的 A2/A5 也验证了逐字节相同。所以"不动"不会伤到已经 Pass 的用例 1。',
     '   A 组 9 组含 `ignore_same=True` 的 A2/A5 也验证了逐字节相同。所以"不动"不会伤到已经 Pass 的用例 1。'),
    ('A2/A5 带 `ignore_same=True`，A4 是 `r=0`，A6 是 fp16、A7 是"尾批 `ptr_x[b] == m`"、\n'
     'A8 是 `k=1`。**8/8 逐字节相同 ⇒ §1.1 的不可见性推导不是纸面推导，是实测。**',
     'A2/A5 带 `ignore_same=True`，A4 是 `r=0`，A6 是 fp16、A7 是**中段空批**（`ptr_x[b] == ptr_x[b+1]`，\n'
     '`_force_empty` 按 `floor(k*b/e)` 散布，造不出尾批全空）、A8 是 `k=1`。\n'
     '**A9 是尾批全空**：`ptr_x = [0, 40, 40]`（批 1 没有 x 点、起点正好 `= n = m`）、`ptr_y = [0, 20, 40]`\n'
     '（`i >= 20` 的 20 条查询落在 `b = 1`）；`x == y` 逐点相同但**批划分不同**，\n'
     '`v218` 走 `[n,n)` 空转 + `[0,n)`，`v228` 由 `40 % 40 == 0` 走 `[0,m)` —— **逐字节仍然相同（eq(0)）**，\n'
     '这是 §1.1 第 3 行的直接实测。\n'
     '**9/9 逐字节相同 ⇒ §1.1 的不可见性推导不是纸面推导，是实测。**'),
    ('   **不证明"这个语义是判题机的语义"**。B 组 4/4 与 A 组 8/8 合起来只支持"改动是干净的单变量"。',
     '   **不证明"这个语义是判题机的语义"**。B 组 4/4 与 A 组 9/9 合起来只支持"改动是干净的单变量"。'),
]
for old, new in reps:
    assert notes.count(old) == 1, (notes.count(old), old[:60])
    notes = notes.replace(old, new)

assert '\r' not in notes
ctrl = sorted({ord(c) for c in notes if ord(c) < 0x20 and c not in '\n\t'})
assert not ctrl, ctrl
io.open(NOTES, 'w', encoding='utf-8', newline='\n').write(notes)
print('A 组块已换成 9 行逐字原文；NOTES = %d B' % len(notes.encode('utf-8')))
print('A_BLOCK 行数 =', A_BLOCK.count('\n') + 1)
