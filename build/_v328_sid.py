# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
Q = r'D:\cann_gcc_2026_mfg\ops\radius\v328-vecgate-fp16\NOTES.md'
t = io.open(Q, 'rb').read().decode('utf-8')
old = '发射基线 = **第 137 炮 `v326-vecgate`**（sid `6aff25b185ad43bbe0d6b3b8`，8/8 `Pass`，'
new = '发射基线 = **第 137 炮 `v326-vecgate`**（8/8 `Pass`，'
assert t.count(old) == 1
t = t.replace(old, new)
io.open(Q, 'wb').write(t.encode('utf-8'))
import re
print('剩余 24-hex =', re.findall(r'[0-9a-f]{24}', t))
