# -*- coding: utf-8 -*-
import io

p = 'ops/radius/v2475-us4prep/NOTES.md'
s = io.open(p, encoding='utf-8', newline='').read()
rep = [
    ('原 L2448 `}` 之后', '血统 L2448 `}` 之后 / 本包 **L2457-2459**'),
    ('- 原址（原 L2508-2509）', '- 原址（血统 L2508-2509 ⇒ 本包 **L2522-2525**）'),
    ('（原 L2615 区）', '（血统 L2615-2617 ⇒ 本包 L2631-2633）'),
    ('（原 L2571-2572，排干 x+y）', '（血统 L2571-2572 ⇒ 本包 **L2587-2588**，排干 x+y）'),
    ('（原 L2568-2569）', '（血统 L2568-2569，fp16）'),
    ('`Cast(rawYf, rawYh)` 在 L2515', '`Cast(rawYf, rawYh)` 在血统 L2515 / 本包 L2532'),
    ('`DataCopyPad` 落点 L2473', '`DataCopyPad` 落点（血统 L2473 / 本包 L2484）'),
]
for a, b in rep:
    if a not in s:
        raise SystemExit('miss: ' + a)
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
t = io.open(p, encoding='utf-8', newline='').read()
bad = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in '\n\t']
print('ok bytes=%d CR=%d ctrl=%s' % (len(t.encode()), t.count('\r'), bad))
