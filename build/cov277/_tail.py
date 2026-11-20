# -*- coding: utf-8 -*-
import io

t = io.open('build/overnight/FIRE_1118.md', encoding='utf-8', newline='').read()
io.open('build/cov277/_tail.txt', 'w', encoding='utf-8', newline='\n').write(t[-1500:])
print('lines', t.count('\n'), 'bytes', len(t.encode('utf-8')))
