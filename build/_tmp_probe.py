# -*- coding: utf-8 -*-
import io
t = io.open('ops/radius/v218-wrapscan/NOTES.md', encoding='utf-8', newline='').read()
i = t.find('S3')
with io.open('build/_tmp.txt', 'w', encoding='utf-8', newline='\n') as f:
    f.write(t[max(0, i - 500):i + 900])
print('done', len(t))
