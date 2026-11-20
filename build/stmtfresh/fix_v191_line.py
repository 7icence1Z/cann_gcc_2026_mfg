# -*- coding: utf-8 -*-
"""修 REPORT 里关于 v191 的一行（它并非 no-op），并重新生成。"""
import io, os
HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, 'gen_report.py')

NEW = ('   同时提醒：`v183-fullwinlocal` 的 `row1` 实测写的是 `j + 0`（`v183:135`，**全局**，名不副实，对局部号零信息）；'
       '`v191-localj` 的 `xj0 = (b > 0 && b < a.bx) ? a.px[b] : 0`（`:246`）**确实是局部号**（`b` 会无条件前进），'
       '它配全量窗读 **0.45** vs `v169`（全量窗 + 全局 `row1`）**0.50625** ⇒ **方向同样支持全局号**'
       '（该包被 lead 判为带 bug，故只作旁证）。⇒ 三个可引的方向全部指向全局；**`v183` 才是不能引用的那个**。')

src = io.open(GEN, encoding='utf-8', newline='').read()
lines = src.split('\n')
hit = [i for i, L in enumerate(lines) if 'v191-localj' in L and 'no-op' in L]
assert len(hit) == 1, hit
print('replacing gen_report.py line', hit[0] + 1)
lines[hit[0]] = NEW
src2 = '\n'.join(lines)
assert '\r' not in src2
io.open(GEN, 'w', encoding='utf-8', newline='\n').write(src2)
print('gen_report.py updated, bytes=%d' % len(src2.encode('utf-8')))
