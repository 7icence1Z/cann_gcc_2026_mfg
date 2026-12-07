# -*- coding: utf-8 -*-
"""收尾补丁：
  ① 诊断宏改名 `C3DBG42` → `V2047_C3_BAND_PROBE`（与父包 `V2007_C3AN_PROBE` 同体例），
     并把测试驱动的 `#define` 改成**默认关闭**（env `C3DBG=1` 才开）⇒ 交付态与门禁态一致。
  ② 把 `RadiusHalfArith` 的 `HT()` 修法回写进生成器 `make_v2047.py`，防止重生成把 SFINAE 死因带回来。
"""
import io
import re

KP = 'ops/radius/v2047-c3-fp16/op_kernel/radius.cpp'
k = io.open(KP, encoding='utf-8', newline='').read()
n1 = k.count('C3DBG42')
k = k.replace('C3DBG42', 'V2047_C3_BAND_PROBE')
# 探针注释也点名一下
k = k.replace('static thread_local long long g_c3dbg[64] = {0};',
              'static thread_local long long g_c3dbg[64] = {0};   // 诊断用，判题不定义该宏')
io.open(KP, 'w', encoding='utf-8', newline='\n').write(k)

TP = 'build/v2047_c3/test_c3_fp16.py'
t = io.open(TP, encoding='utf-8', newline='').read()
t = t.replace('C3DBG42', 'V2047_C3_BAND_PROBE')
A = """        '#define V2047_C3_BAND_PROBE 1' if vec else '',"""
B = """        '#define V2047_C3_BAND_PROBE 1' if (vec and os.environ.get('C3DBG')) else '',"""
assert t.count(A) == 1
t = t.replace(A, B)
assert 'import os' in t
io.open(TP, 'w', encoding='utf-8', newline='\n').write(t)

# ---- 生成器回写 ----
GP = 'build/v2047_c3/make_v2047.py'
g = io.open(GP, encoding='utf-8', newline='').read()
old = 'decltype(void((HT)0 + (HT)0))'
assert g.count(old) == 1, g.count(old)
g = g.replace(old, 'decltype(void(HT() + HT()))')
io.open(GP, 'w', encoding='utf-8', newline='\n').write(g)
print('probe renamed (%d sites); generator backported' % n1)
print('CRLF kernel =', io.open(KP, 'rb').read().count(b'\r\n'),
      '/ test =', io.open(TP, 'rb').read().count(b'\r\n'))
