# -*- coding: utf-8 -*-
"""给 v2285_ext_b40.py 的默认矩阵补上 k&7==0 的两档（kW=false 的臂）：
判题 c6 的 k 若为 8（`k<64 ∧ D=2 ∧ !fp16 ⇒ NB=512` 那一档），`kW=(k&7)!=0` 就是 **false**
⇒ 它可能根本不进 `kDir` 臂。这一档必须自己量，不能靠 k=12/20/28 的读数外推。
"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2285_ext_b40.py'
t = io.open(P, encoding='utf-8').read()
old = "        ('ext-c3-k64-f16', 16385, 512, 64, 6.0, 0, 'f16'),"
new = ("        ('ext-c6-k8-m4096-n8k', 8192, 4096, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k32-m4096-n8k', 8192, 4096, 32, 6.0, 0, 'f32'),\n"
       "        ('ext-c3-k64-f16', 16385, 512, 64, 6.0, 0, 'f16'),")
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('RESULT: OK')
