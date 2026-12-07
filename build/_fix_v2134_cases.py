# -*- coding: utf-8 -*-
"""[一次性补丁] 把 v2134_verify.py 里 r=1.0 的五个用例改成"干净回退"档（exp_csr=0）。

理由（实测）：r=1.0 时格边长 cs = max(span/G, r) = r = span ⇒ 全空间塌成 1~4 格 ⇒
每格查询数 nq = m（1252 / 4096 / 5120）> pcap ⇒ 内核 CSR 入口在 **40 核上一致返回 false**
（`ok=0/40`、`unw=0/0`、`viol=0`、`Σnq==m`、A==B 全绿）。这是 `nq > pcap` 的溢出保护**按设计**成立，
不是失败 ⇒ 记为回退档，并保留它作为"稠密端不进 CSR 臂"的常设证据。
"""
import io

P = 'build/v2134_verify.py'
t = io.open(P, encoding='utf-8').read()
names = ['c3-r1000', 'c4-r1000', 'c4-r1000-ign', 'c5-r1000', 'c5-r1000-ign']
n = 0
lines = t.split('\n')
for i, ln in enumerate(lines):
    s = ln.strip()
    if not s.startswith("('"):
        continue
    if s.split("'")[1] not in names:
        continue
    assert s.endswith("1, 'FB'),"), s
    lines[i] = ln[:ln.rindex("1, 'FB'),")] + "0, 'FB'),"
    n += 1
t2 = '\n'.join(lines)
io.open(P, 'w', encoding='utf-8', newline='\n').write(t2)
print('patched', n)
for ln in t2.split('\n'):
    if 'r1000' in ln:
        print(ln.strip()[:118])
