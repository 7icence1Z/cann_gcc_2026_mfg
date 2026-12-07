# -*- coding: utf-8 -*-
"""把「形状门外」的四例标成 `-rej`（期望 0 核进 CSR 臂 + golden 由回落路径给出），
并补一行注释指明准入门在 kernel L4217-4224（`kAny=false` 下的 kW / !kW 两套窗口）。
这样默认矩阵的 PASS/FAIL 口径 = 「每例都符合它自己的预期」，不再拿 0 核当失败。
"""
import io

P = r'D:\cann_gcc_2026_mfg\build\v2285_ext_b40.py'
t = io.open(P, encoding='utf-8').read()

old = ("        ('ext-k8-m1024-n8k', 8192, 1024, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m2048-n8k', 8192, 2048, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m4096-rej', 8192, 4096, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k4-m2048-n8k', 8192, 2048, 4, 6.0, 0, 'f32'),")
new = ("        # ⚠️ 形状门外对照（kernel L4217-4224，`kAny=false`）：kW=(k%8!=0) 只收\n"
       "        #   `D=2 ∧ !FP16 ∧ k∈[9,31] ∧ n∈[4096,8192] ∧ m>=1024`；!kW 只收 `k>=32`。\n"
       "        #   ⇒ k∈{4,8} 无论如何都进不来（40 核一致 return false，golden 走回落路径），\n"
       "        #   这不是缺陷，是准入门；同窗口内 k%4==0 的合法值只有 **12/20/28**（三个都测了）。\n"
       "        ('ext-k8-m1024-rej', 8192, 1024, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m2048-rej', 8192, 2048, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k8-m4096-rej', 8192, 4096, 8, 6.0, 0, 'f32'),\n"
       "        ('ext-k4-m2048-rej', 8192, 2048, 4, 6.0, 0, 'f32'),")
print('hit =', t.count(old))
assert t.count(old) == 1
t = t.replace(old, new)
out = t.encode('utf-8')
assert b'\r\n' not in out
open(P, 'wb').write(out)
print('RESULT: OK')
