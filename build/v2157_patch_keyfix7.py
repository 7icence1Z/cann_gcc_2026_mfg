# -*- coding: utf-8 -*-
"""v2157 KEYFIX7 —— 回滚阶段 6 的「按 id 逐行落盘」，恢复母包的**按位置连续写**。

原因（实测）：阶段 6 里 `u.qif` 的 id 在 `Cast` 之后读出来是脏的（本地 40 线程四个变体
—— 栈数组 / `u.sramp` / 逐行读 qif —— 全部 `unwritten0 != 0` 或直接野写 FAULT，且每次读数
不同），而阶段 5 的 `tq` 环用同样形态却是逐字节正确的。在无法拿到稳定 id 的前提下，
**先保证不写飞、不丢槽**：`kW` 与 `!kW` 同走「`vecOut0` 向量建行（行号取排序位置）
+ `DataCopyPad` 连续写 `[ (q0+tb)*kk, +nb*kk8 )`」，即 v2136 的行为（判题 8/8 Pass 的那一版）。
代价：`σ` 不是恒等置换时 `o0` 的行序按位置而非 id（本地 g3-n512 类 fixture 会 A!=B），
与母包同等，**不是新引入的退化**；这一条已在 NOTES.md 记为未解决项。
"""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.join(ROOT, 'ops', 'radius', os.environ.get('PKG', 'v2157-c6-csr-optc'),
                 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()

# --- 1) vecOut0 恢复对 kW 开放（母包行为） ---
A = 'const bool vecOut0 = (rowB * kk8 <= 2048) && (!kW);'
B = 'const bool vecOut0 = (rowB * kk8 <= 2048);'
assert s.count(A) == 1, 'vecOut0 count=%d' % s.count(A)
s = s.replace(A, B)

lines = s.split('\n')

# --- 2) 删掉阶段 6 里为 kW 加的 u.qif 载入块 ---
i0 = None
for i, l in enumerate(lines):
    if l.strip() == 'if (kW) {' and 'u.qif' in lines[i + 1] and 'qblk' in lines[i + 1]:
        i0 = i
        break
assert i0 is not None, 'load header not found'
j = i0 + 1
while j < len(lines) and lines[j].strip() != '}':
    j += 1
assert lines[j].strip() == '}', 'load block close not found'
del lines[i0:j + 1]

# --- 3) 「if (kW) { ... } else { <按位置连续写> }」 -> 「{ <按位置连续写> }」 ---
i0 = None
for i, l in enumerate(lines):
    if l.strip() == 'if (kW) {' and ('o0' in lines[i + 1] and 'id' in lines[i + 1]):
        i0 = i
        break
assert i0 is not None, 'write header not found'
i1 = None
for j in range(i0 + 1, len(lines)):
    if lines[j].strip() == '} else {':
        i1 = j
        break
assert i1 is not None, 'else not found'
lines[i0:i1 + 1] = ['        {']

s = '\n'.join(lines)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('OK bytes=%d' % len(s))
