# -*- coding: utf-8 -*-
"""[v2278] 修第 4 条腿（`real == 0` 空池批分支）：三条写回支漏了 `(!kDir)` 门 + padlen 漏了 `kDir?kk:kk8`。
管线：python -B build\v2278_patch.py && python -B build\v2278_fix7.py
（不再追加 `syncAll #6`：`#4/#5` 已经覆盖，`kDir` 完全不读 `gST`。）"""
import io
import sys

KER = r'ops\radius\v2278-c6-rowdirect\op_kernel\radius.cpp'
L = io.open(KER, encoding='utf-8', newline='').read().split('\n')

# (0) 关键 1 行：`kDir` 与 `stB=0` 的自洽 —— H 组（gBB/gPH/gQH）在 Stage 3 后已死，
#     不能再把 `(!hInO1)` 当条件（否则 `stB=0` 却走 `!kDir` ⇒ S5 往 0 字节 gST 写、越界踩 o1）。
n0 = 0
for i, l in enumerate(L):
    if 'const bool kDir = kCanDirect && (!hInO1) && (!cnInO1) && (!qxInO1)' in l:
        L[i] = l.replace('(!hInO1) && ', '')
        n0 += 1
print('kDir 去 (!hInO1) 处数', n0)
if n0 != 1:
    sys.exit(1)

# (1) 定位第 4 条腿：`t * kk8`（不是 `tq`）的标量写回
idx = [i for i, l in enumerate(L) if 'RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32, (int64_t)t * kk8, kk);' in l]
print('leg4 ROWSCAL sites', [i + 1 for i in idx])
if len(idx) != 1:
    sys.exit(1)
i0 = idx[0]
if 'if (kW && kScal) {' not in L[i0 - 1]:
    print('!! unexpected line above', repr(L[i0 - 1][:80])); sys.exit(1)
L[i0 - 1] = L[i0 - 1].replace('if (kW && kScal) {', 'if (kW && kScal && (!kDir)) {')

# (2) 紧随其后的 `} else if (kW) {`
j = None
for k in range(i0 + 1, min(i0 + 12, len(L))):
    if '} else if (kW) {' in L[k]:
        j = k
        break
print('leg4 elseif at', None if j is None else j + 1)
if j is None:
    sys.exit(1)
L[j] = L[j].replace('} else if (kW) {', '} else if (kW && (!kDir)) {')

# (3) 同一腿 `else` 支的 padlen
g = None
for k in range(j + 1, min(j + 14, len(L))):
    if 'DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()[(uint32_t)(t * kk8)],' in L[k]:
        g = k
        break
print('leg4 gO1 copy at', None if g is None else g + 1)
if g is None:
    sys.exit(1)
if '(uint32_t)(kk8 * 8)' not in L[g + 1]:
    print('!! padlen line', repr(L[g + 1][:100])); sys.exit(1)
L[g + 1] = L[g + 1].replace('(uint32_t)(kk8 * 8)', '(uint32_t)((kDir ? kk : kk8) * 8)')

src = '\n'.join(L)
io.open(KER, 'w', encoding='utf-8', newline='\n').write(src)
print('FIX7 OK bytes=%d lines=%d kDir=%d' % (len(src.encode('utf-8')), src.count('\n') + 1, src.count('kDir')))
