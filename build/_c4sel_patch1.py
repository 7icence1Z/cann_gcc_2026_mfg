import io

p = 'build/c4sel_mknotes.py'
s = io.open(p, encoding='utf-8').read()
a = ('- 附带的必然结果：本发**对 8 格全部**输出 -1（不只 c4）⇒ 判题必然 WA，`Pass` 掉是设计意图。')
b = ('- 附带的必然结果：本发对**走单元臂的 c4 / c5 / c6** 输出 -1；其余 5 格'
     '（c1/c2/c3/c7/c8，走 grid/seg 臂）**根本进不了这段代码** ⇒ 输出不变 ⇒ '
     '判题整体必 WA（三格错就够），`Pass` 掉是设计意图。')
assert s.count(a) == 1, s.count(a)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s.replace(a, b))
print('patched')
