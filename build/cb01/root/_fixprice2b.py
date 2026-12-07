# -*- coding: utf-8 -*-
import io
P = 'build/cb01/root/PRICE2.md'
s = io.open(P, encoding='utf-8', newline='').read()

o = ('   **教训：`AGENTS.md` 的旋钮表是**多代累积**的，同一个常数可能已经被后续包回退过 ——\n'
     '   **凡是"当前代码里的常量值"，必须回源码读，不许引 `AGENTS`。**')
n = ('   **教训：`AGENTS.md` 的旋钮表是多代累积的，同一个常数可能已经被后续包回退过 ——\n'
     '   凡是"当前代码里的常量值"，必须回源码读，不许引 `AGENTS`。**')
assert s.count(o) == 1, s.count(o)
s = s.replace(o, n)

o2 = '## 5. 本文两次作废的原因（先自检再报）'
n2 = '## 5. 本文三次作废的原因（先自检再报）'
assert s.count(o2) == 1
s = s.replace(o2, n2)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('EXIT=0')
