# -*- coding: utf-8 -*-
"""一次性补丁：build_pkg.py 里 `sizeof(DT_X)` 在 CORE 段内不可见（DT_X 是门口/Process 的模板参数）
⇒ 换成等价的局部常量 eszy = FP16 ? 2 : 4。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
P = r'build/v1972_us4/build_pkg.py'
t = io.open(P, encoding='utf-8', newline='').read()

a1 = "    '    const uint32_t yby = (uint32_t)(nq * (int64_t)DD) * (uint32_t)sizeof(DT_X);',"
b1 = ("    '    const uint32_t eszy = (FP16 ? 2u : 4u);                      "
      "// = sizeof(DT_X)；此处 DT_X 不可见（它是门口/Process 的模板参数）',\n"
      "    '    const uint32_t yby  = (uint32_t)(nq * (int64_t)DD) * eszy;',")

a2 = '    const uint32_t yby = (uint32_t)(nq * (int64_t)DD) * (uint32_t)sizeof(DT_X);'
b2 = ('    const uint32_t eszy = (FP16 ? 2u : 4u);                      '
      '// = sizeof(DT_X)；此处 DT_X 不可见（它是门口/Process 的模板参数）\n'
      '    const uint32_t yby  = (uint32_t)(nq * (int64_t)DD) * eszy;')

assert t.count(a1) == 1, t.count(a1)
t = t.replace(a1, b1)
assert t.count(a2) == 1, t.count(a2)   # a1 是 a2 的超串 ⇒ 必须先把 a1 换掉再数
t = t.replace(a2, b2)
for i, ln in enumerate(t.split('\n')):
    if 'sizeof(DT_X)' in ln:
        print('  仍用 DT_X（门口段，合法） L%d: %s' % (i + 1, ln.strip()[:100]))
io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('patched: sizeof(DT_X) -> eszy  (2 places)')
