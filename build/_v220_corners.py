# -*- coding: utf-8 -*-
import hashlib
import io

out = []
for p in ('ops/radius/v219-wraplocal/op_kernel/radius.cpp',
          'ops/radius/v191-localj/op_kernel/radius.cpp',
          'ops/radius/v218-wrapscan/op_kernel/radius.cpp',
          'ops/radius/v220-fulllocal/op_kernel/radius.cpp'):
    b = open(p, 'rb').read()
    out.append('%-46s %s %6d B' % (p, hashlib.md5(b).hexdigest(), len(b)))
txt = '\n'.join(out) + '\n'
with io.open('build/_v220_corners.log', 'w', encoding='utf-8', newline='\n') as f:
    f.write(txt)
print(txt)
