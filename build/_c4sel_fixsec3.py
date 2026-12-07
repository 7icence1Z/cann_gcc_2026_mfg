# -*- coding: utf-8 -*-
"""一次性：把 c4sel_mkpgate.py 模板里的 §3 段换成 {sec3} 字段（避免 f-string 花括号冲突）。"""
import io

P = 'build/c4sel_mkpgate.py'
s = io.open(P, encoding='utf-8', newline='').read()
i = s.index('## §3 闸（**这一节是本发能不能被读懂的命门**）')
j = s.index('## §4 预登记判据')
assert i < j, (i, j)
# 保留 header 之前的缩进，插 {sec3}
s = s[:i] + '{sec3}\n' + s[j:]
assert s.count('{sec3}') == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched, len', len(s))
