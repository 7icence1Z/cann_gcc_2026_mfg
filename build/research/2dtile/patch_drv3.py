# -*- coding: utf-8 -*-
"""修正 drv.cpp 里 ST3 的插入位置：必须在 ST2 那条 fprintf **整句结束后**。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\research\2dtile\drv.cpp'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r\n' not in t
add = ('    fprintf(stderr, "ST3 cmp=%lld gmsk=%lld cvi=%lld\\n",\n'
       '            (long long)g_n_cmp, (long long)g_n_gmsk, (long long)g_n_cvi);\n')
# 先删掉上次插错的那两行
if add in t:
    t = t.replace(add, '')
    print('已移除上一次的错误插入')
# 定位 ST2 整句：从 'ST2 gath=' 起，找到其后第一个以 ');' 结尾的行
i = t.index('ST2 gath=')
j = t.index(');', t.index('g_wrm_inv[0]', i)) + 2
j = t.index('\n', j) + 1
assert 'ST3 cmp=' not in t
t = t[:j] + add + t[j:]
with io.open(P, 'wb') as f:
    f.write(t.encode('utf-8'))
print('ST3 已重新插入；drv.cpp %d B' % len(t.encode('utf-8')))
print('\n'.join(t.split('\n')[i_line] for i_line in range(0, 0)) or '')
for ln in t.split('\n'):
    if 'ST2 ' in ln or 'ST3 ' in ln or 'g_wrm_inv' in ln:
        print('   |', ln)
