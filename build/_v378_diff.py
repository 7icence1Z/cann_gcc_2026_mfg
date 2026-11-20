# -*- coding: utf-8 -*-
"""核对：v378 的 DD==2 臂必须与 DD==3 臂**除三处应有差别外逐行同码**。

唯一变量 = 把 v377 已过的 DD==3 快路扩到 DD==2，所以两臂应当逐句同构。
比较口径：**去掉行尾 `// 注释` 后再比**（注释差异不算差异，代码差异算）。
应有差别只有三条：
  ① 门控 `if (DD == 3)` -> `if (DD == 2)`
  ② 少一行 `Gather(pc2, raw, pof, 8u, cw8);`
  ③ 少三行链（第三个通道的 Adds/Mul/Add）

用法： python -B build\_v378_diff.py
"""
import difflib
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')
P = r'D:\cann_gcc_2026_mfg\ops\radius\v378-x0cut2\op_kernel\radius.cpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')


def code(l):
    """去掉行尾注释与缩进，只留可执行代码。"""
    return l.split('//')[0].strip()


def find_arm(marker, gate):
    m = [i for i, l in enumerate(L) if marker in l]
    assert len(m) == 1, ('marker 命中 %d 次: %r' % (len(m), marker))
    s = None
    for i in range(m[0], len(L)):
        if L[i].strip() == gate:
            s = i
            break
    assert s is not None, gate
    for j in range(s, len(L)):
        if L[j].strip().startswith('continue;'):
            return s, j + 2
    raise SystemExit('找不到臂尾')


i3, e3 = find_arm('[v377 \u00b7 \u672c\u70ae\u552f\u4e00\u53d8\u91cf] \u4e00\u7ef4 x0 \u9884\u7b5b + \u538b\u5b9e', 'if (DD == 3) {')
i2, e2 = find_arm('[v378 \u00b7 \u672c\u70ae\u552f\u4e00\u53d8\u91cf]', 'if (DD == 2) {')
print('DD==3 \u81c2 = L%d..L%d  (%d \u884c)' % (i3 + 1, e3, e3 - i3))
print('DD==2 \u81c2 = L%d..L%d  (%d \u884c)' % (i2 + 1, e2, e2 - i2))

a3 = [code(l) for l in L[i3:e3] if code(l)]
a2 = [code(l) for l in L[i2:e2] if code(l)]
diff = [l for l in difflib.unified_diff(a3, a2, 'DD3arm', 'DD2arm', lineterm='', n=0)
        if not l.startswith(('---', '+++', '@@'))]

print('\n--- \u4fe9\u81c2\u4ee3\u7801\u5dee\u5f02 ---')
for l in diff:
    print(l)

expect_del = {
    'if (DD == 3) {',
    'Gather(pc2, raw, pof, 8u, cw8);',
    'Adds(tt, pc2, -yy2, aw);',
    'Mul(tt, tt, tt, aw);',
    'Add(d2, d2, tt, aw);',
}
expect_add = {'if (DD == 2) {'}
got_del = {l[1:] for l in diff if l.startswith('-')}
got_add = {l[1:] for l in diff if l.startswith('+')}
ok = (got_del == expect_del and got_add == expect_add)
print('\n\u5220\u9664\u884c = \u671f\u671b\u96c6\u5408\uff1f', got_del == expect_del)
print('\u65b0\u589e\u884c = \u671f\u671b\u96c6\u5408\uff1f', got_add == expect_add)
if got_del != expect_del:
    print('  \u610f\u5916\u5220\u9664:', sorted(got_del - expect_del))
    print('  \u5e94\u5220\u672a\u5220:', sorted(expect_del - got_del))
if got_add != expect_add:
    print('  \u610f\u5916\u65b0\u589e:', sorted(got_add - expect_add))
    print('  \u5e94\u589e\u672a\u589e:', sorted(expect_add - got_add))
print('\n\u7ed3\u8bba:', 'PASS \u2014\u2014 \u4e24\u81c2\u9010\u53e5\u540c\u6784\uff0c\u53ea\u5dee\u90a3\u4e09\u5904' if ok else 'FAIL \u2014\u2014 \u6709\u610f\u5916\u5dee\u5f02')
sys.exit(0 if ok else 1)
