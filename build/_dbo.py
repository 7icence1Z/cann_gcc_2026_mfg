# -*- coding: utf-8 -*-
import difflib, io, os
ROOT = os.path.abspath('.')
def rtext(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()
h72 = rtext('ops/radius/v2072-t11-combo/op_host/radius.cpp')
h94 = rtext('ops/radius/v2094-us4-qvs-l1-fix/op_host/radius.cpp')
L2A = '        // ---- [v2093 · L2a]'
NEXT = '\n\n        // ---- [v325] 查询分块宽度'
i0 = h94.index(L2A); j0 = h94.index(NEXT, i0)
l2a = h94[i0:j0]
SPIN = '        uint32_t spin = 0u;'
i1 = h72.index(SPIN); j1 = h72.index(NEXT, i1)
spin = h72[i1:j1]
out = h94.replace(l2a, spin)
for op in difflib.SequenceMatcher(None, h72.split('\n'), out.split('\n'), autojunk=False).get_opcodes():
    if op[0] == 'equal':
        continue
    tag, i1, i2, j1, j2 = op
    print(tag, 'i', i1, i2, 'j', j1, j2)
    print('  OLD:', repr('\n'.join(h72.split('\n')[i1:i2])[:300]))
    print('  NEW:', repr('\n'.join(out.split('\n')[j1:j2])[:300]))
