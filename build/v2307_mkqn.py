# -*- coding: utf-8 -*-
"""[v2307] 生成 c6 核查脚本（复用 v2304_qn.py 的插桩口径，只换被测包；不改冻结脚本）。"""
import io

s = io.open('build/v2304_qn.py', encoding='utf-8').read()
old = "PACKS = [('P', 'v2285-c3-c6-combo'), ('5', 'v2295-c6-qsmall'), ('4', 'v2304-c6-batchcast')]"
assert s.count(old) == 1
s = s.replace(old, "PACKS = [('4', 'v2304-c6-batchcast'), ('7', 'v2307-c4c6-combo')]")
s = s.replace("OUT = os.path.join(ROOT, 'build', 'v2304_out')",
              "OUT = os.path.join(ROOT, 'build', 'v2307_qnout')")
s = s.replace('build/v2304_qn.py', 'build/v2307_qn.py')
assert 'v2307-c4c6-combo' in s and 'v2307_qnout' in s
io.open('build/v2307_qn.py', 'w', encoding='utf-8', newline='\n').write(s)
print('wrote build/v2307_qn.py %d B' % len(s))
