# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
old = '* 本包若在真机上 **Runtime Error**：说明"在分块循环体最前面加一个 `continue`"这个形态有毒\n  （例如 `SetFlag/WaitFlag` 的配额没配平）⇒ 立即撤，不要重发。'
new = '* 本包若在真机上 **Runtime Error**：说明这层控制流改动（`if` 包裹）踩了 `SetFlag/WaitFlag` 的配额\n  ⇒ 立即撤，不要重发；先在 devlab 上做一次真机 `rc=0` 编译 + OUTBIN 对拍。'
for pkg in ['v394-ab-nohit', 'v395-ab-nogm', 'v396-ab-noarith', 'v398-ab-negctl']:
    p = 'ops/radius/%s/NOTES.md' % pkg
    s = io.open(p, encoding='utf-8', newline='').read()
    if old not in s:
        print('SKIP(not found) %s' % pkg)
        continue
    s = s.replace(old, new)
    assert '\r' not in s
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
    print('fix %s' % pkg)
