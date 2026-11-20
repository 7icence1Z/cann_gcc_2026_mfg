# -*- coding: utf-8 -*-
import io

p = 'build/research/secgate/mk_notes.py'
s = io.open(p, encoding='utf-8', newline='').read()

old = "w('\u5b83\u548c `f` \u662f\u4e24\u4ef6\u4e8b\uff1a`f` \u53ea\u5728 `P \u2248 visits` \u65f6\u624d\u662f\u4e3b\u9879\u3002')"
print('hit', s.count(old))
if s.count(old) != 1:
    raise SystemExit('MISS')
new = ("w('它和 `f` 是两件事：`f` 只在 `P ≈ visits` 时才是主项。**`P` 是模型给的上界**')\n"
       "w('（按\"搬到最后一条查询攒满的那一块\"之前的全部 chunk 计），真机不会比它更多。')")
s = s.replace(old, new)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
