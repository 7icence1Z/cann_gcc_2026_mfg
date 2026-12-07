# -*- coding: utf-8 -*-
"""k=8 的 m=4096 用例被容量闸挡住（0 核进 CSR 臂，属合法 `return false`）⇒ 按 m 递减补三档，
把 k=8 这一档的 `kDir` 读数逼出来（判题 c6 若为 k=8，需要的是这一档，不是 k=12/20/28）。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2285_ext_b40.py'
t = io.open(P, encoding='utf-8').read()
old = "        ('ext-c6-k8-m4096-n8k', 8192, 4096, 8, 6.0, 0, 'f32'),"
new = ("        ('ext-k8-m1024-n8k', 8192, 1024, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m2048-n8k', 8192, 2048, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m4096-rej', 8192, 4096, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k4-m2048-n8k', 8192, 2048, 4, 6.0, 0, 'f32'),")
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
# 容量闸合法拒绝的对照例：0 核进 CSR 臂也算 PASS（golden 走回落路径），单独标注
old2 = "        want = 40 if (k % 4) == 0 else 0"
new2 = ("        want = 40 if (k % 4) == 0 else 0\n"
        "        if name.endswith('-rej'):   # 容量闸合法拒绝：0 核进 CSR 臂，golden 由回落路径给出\n"
        "            good = bool(ok) and nc == 0")
print('hit2 =', t.count(old2))
assert t.count(old2) == 1
t = t.replace(old2, new2)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('RESULT: OK')
