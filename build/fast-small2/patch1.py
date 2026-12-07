# -*- coding: utf-8 -*-
import io
p = 'build/fast-small2/LAW.md'
t = io.open(p, encoding='utf-8').read()
t = t.replace('| c1 | 8.997 | 8.927（`v920`，8/8） |',
              '| c1 | 8.997 | 8.927（`v920`，8/8；8.740 那发 1/8 不计，§1/§6） |')
io.open(p, 'w', encoding='utf-8').write(t)
print('ok', t.count(chr(10)) + 1)
