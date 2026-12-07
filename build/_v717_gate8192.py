# -*- coding: utf-8 -*-
import hashlib
import io

p = r'ops\radius\v717-spfix\op_kernel\radius.cpp'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t

a = """    //   `n <= 8191`：c6 的判题分箱是 `n < 8192`（v534）；上界留 64 lane 补位空间 ⇒ `[n, n+64)` 全在 UB 内。
    //   `k <= 63`、`D == 2`、`!FP16`、`!seg`、`r > 0`：c6 的其余属性。
    if (DD != 2) { return false; }
    if (a.seg) { return false; }
    if (a.n < 1024 || a.n > 8191) { return false; }"""
b = """    //   `n <= 8192`：c6 的判题分箱是 `n < 8192`（v534）⇒ 上界不再收窄；UB 每个坐标面留 64 lane 补位
    //   ⇒ 建表期读到的最大下标 `n + 63 = 8255 < 8256` 恒在面内。
    //   `k <= 63`、`D == 2`、`!FP16`、`!seg`、`r > 0`：c6 的其余属性。
    if (DD != 2) { return false; }
    if (a.seg) { return false; }
    if (a.n < 1024 || a.n > 8192) { return false; }"""
assert t.count(a) == 1
t = t.replace(a, b)

# 注释里的残留示例改名，避免与真代码混淆
t = t.replace('（v711 在这里用了 `Duplicate(fB[cul], ...)`，基址 4 B 粒度 ⇒ c6 RE 的主嫌疑）。',
              '（v711 在这里用了 `Duplicate(fB[<cul>], ...)`，基址 4 B 粒度 ⇒ c6 RE 的主嫌疑）。')

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
raw = io.open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'), 'md5', hashlib.md5(raw).hexdigest().upper())
for pat in ['a.n > 8192', 'a.n > 8191', 'duplicate(fb[cul]', 'Duplicate(fB[cul]']:
    print(('OK  ' if pat in t else 'MISS'), pat, t.count(pat))
