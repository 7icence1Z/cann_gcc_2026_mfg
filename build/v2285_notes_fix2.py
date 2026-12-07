# -*- coding: utf-8 -*-
"""修 NOTES.md §4 的一处口径：形状内 15 例里 k%4==0 的是 14 例（k=10 是对照）。"""
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2285-c3-c6-combo\NOTES.md'
t = io.open(P, encoding='utf-8').read()
old = "**19/19 PASS**：形状内 15 例中 `k%4==0` 的 **15 例全部 40/40 核 `kDir=1`**"
new = "**19/19 PASS**：形状内 15 例中 `k%4==0` 的 **14 例全部 40/40 核 `kDir=1`**"
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
old2 = "；形状外 4 例（`k∈{4,8}`）**0 核进 CSR 臂**（预期，见下） |"
new2 = "，唯一对照例 `k=10` 为 `kDir=0/40`（`stB=0`、`@@RS=4096` = 标量写路径）；形状外 4 例（`k∈{4,8}`）**0 核进 CSR 臂**（预期，见 §4.1） |"
print('hit2 =', t.count(old2))
assert t.count(old2) == 1
t = t.replace(old2, new2)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('bytes %d / lines %d' % (len(out), out.count(b'\n')))
print('RESULT: OK')
