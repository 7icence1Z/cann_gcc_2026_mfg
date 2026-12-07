# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
p = 'build/v2117_verify.py'
t = io.open(p, encoding='utf-8', newline='').read()
t = t.replace('),    (', '),\n    (')
io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('\n'.join(t.split('\n')[36:45]))
