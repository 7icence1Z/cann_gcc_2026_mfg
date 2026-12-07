# -*- coding: utf-8 -*-
"""只删整行注释腾源码字节：归档 → 删除 → 校验"非注释行逐字节不变"。"""
import io, os, re, sys

PKG = 'ops/radius/v2291-c5-flatq3'
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')
ARC = 'build/c5_arch/RADIUS_COMMENTS_ARCHIVE.md'
BUDGET = 386000

def is_full_comment(l):
    return l.lstrip().startswith('//')

def ver_of(l):
    m = re.search(r'\[v(\d{4})', l)
    return int(m.group(1)) if m else 0        # 无版本标注 ⇒ 按 0（最老）处理

s = io.open(KER, encoding='utf-8', newline='').read()
L = s.split('\n')
others = [l for l in L if not is_full_comment(l)]

# ---- 候选：连续 >=2 行整行注释的 run，且 run 内不含受保护字样 ----
PROT = ('CORE-BEGIN', 'CORE-END', 'INJ-ANCHOR')
runs, i = [], 0
while i < len(L):
    if is_full_comment(L[i]) and not any(p in L[i] for p in PROT):
        j = i
        while j < len(L) and is_full_comment(L[j]) and not any(p in L[j] for p in PROT):
            j += 1
        if j - i >= 2:
            runs.append((i, j))
        i = j
    else:
        i += 1

# 每 run 的年龄 = 其内最大版本号（越老越优先删）
cands = []
for (a, b) in runs:
    age = max(ver_of(L[k]) for k in range(a, b))
    nbytes = sum(len((L[k] + '\n').encode()) for k in range(a, b))
    cands.append((age, -nbytes, a, b, nbytes))   # 老优先、同年龄删得多优先
cands.sort()

TARGET = int(sys.argv[1]) if len(sys.argv) > 1 else 11000
taken, freed = [], 0
for age, negb, a, b, nb in cands:
    if freed >= TARGET:
        break
    taken.append((a, b, nb, age)); freed += nb

taken.sort()
dead = set()
for a, b, nb, age in taken:
    for k in range(a, b):
        dead.add(k)

# ---- 归档 ----
out = ['# radius.cpp 注释归档（v2291 腾字节）', '',
       '> 从 `%s` 删除的**整行注释**原文，行号为删除前原文件行号。' % KER,
       '> 删除动机：源码 4 文件上限 386 000 B，需为新臂腾空间；**一行可执行代码都未删**。',
       '> 校验：删除后"非注释行"序列与原文件逐字节相同（脚本内断言）。', '',
       '| run 起-止 | 行数 | 字节 | 最老版本 |', '|---|---|---|---|']
for a, b, nb, age in taken:
    out.append('| %d-%d | %d | %d | %s |' % (a + 1, b, b - a, nb, ('v%d' % age) if age else '无标注'))
out.append('')
for a, b, nb, age in taken:
    out.append('## L%d–L%d（%s，%d B）' % (a + 1, b, ('v%d' % age) if age else '无标注', nb))
    out.append('```cpp')
    out.extend(L[a:b])
    out.append('```')
    out.append('')

new = [L[k] for k in range(len(L)) if k not in dead]
txt = '\n'.join(new)

# ---- 硬校验 ----
assert [l for l in new if not is_full_comment(l)] == others, '非注释行被改动！'
assert txt.count('\r') == 0 and not txt.startswith('\ufeff')

io.open(ARC, 'w', encoding='utf-8', newline='\n').write('\n'.join(out))

tot = 0
for r, d, f in os.walk(PKG):
    for x in f:
        if x.endswith(('.cpp', '.h')):
            tot += os.path.getsize(os.path.join(r, x))
before = tot + len(('\n'.join(L)).encode()) - len(txt.encode())
print('删除 run 数 =', len(taken), ' 行数 =', len(dead), ' 释放 =', freed, ' B')
print('kernel: %d -> %d B' % (len(('\n'.join(L)).encode()), len(txt.encode())))
print('4 文件合计: %d -> %d B  (余 %d)' % (before, tot, BUDGET - tot))

io.open(KER, 'w', encoding='utf-8', newline='\n').write(txt)
b = open(KER, 'rb').read()
print('落盘 CRLF =', b.count(b'\r\n'), ' BOM =', b[:3] == b'\xef\xbb\xbf')
