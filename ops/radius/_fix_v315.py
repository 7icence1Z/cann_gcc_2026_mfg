# -*- coding: utf-8 -*-
"""补齐 v315：README.md（上传集 8 文件之一）+ NOTES 的「预期」「读法」小节名。"""
import io
import shutil

DST = 'ops/radius/v315-row0census'
shutil.copyfile('ops/radius/v314-padempty/README.md', DST + '/README.md')
b = open(DST + '/README.md', 'rb').read()
print('README.md bytes=%d CRLF=%d' % (len(b), b.count(b'\r\n')))

p = DST + '/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '\r\n' not in t
for old, new in (
        ('## §3 预登记（发射前写定，不许事后改）',
         '## §3 预期（预登记，发射前写死，不许事后改）'),
        ('## §4 用例 2–7 的同发读数 = 自带自检',
         '## §4 读法（用例 2–7 的同发读数 = 自带自检）'),
):
    assert t.count(old) == 1, old
    t = t.replace(old, new)
assert '预期' in t and '读法' in t
with io.open(p, 'w', encoding='utf-8', newline='\n') as f:
    f.write(t)
print('NOTES.md 小节名已改：§3 预期 / §4 读法')
