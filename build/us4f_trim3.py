# -*- coding: utf-8 -*-
"""us4f_trim3.py: 最后压 4 行到 140。"""
import io

P = r'D:\cann_gcc_2026_mfg\build\us4_floor_REPORT.md'
t = io.open(P, encoding='utf-8', newline='').read()
n0 = t.count('\n')

pairs = [
    # §0：合并「命令」「探针包」两行
    ('| \u547d\u4ee4 | `US4_BD=<B> US4_VAR=<v> bash us4_case.sh inner <V> 75 32 2048 3 2.0 fp16 <tag>` |\n| \u63a2\u9488\u5305 |',
     '| \u547d\u4ee4 / \u63a2\u9488\u5305 | `US4_BD=<B> US4_VAR=<v> bash us4_case.sh inner <V> 75 32 2048 3 2.0 fp16 <tag>`\uff1b'),
    # §2：两条 bullet 合并
    ('- \u672c\u673a `t0(1)/\u5224\u9898 3.547 = 1.105`',
     '- \u672c\u673a `t0(1)/\u5224\u9898 3.547 = 1.105`'),
]
# 1) §0 行合并
a0 = '| \u547d\u4ee4 | `US4_BD=<B> US4_VAR=<v> bash us4_case.sh inner <V> 75 32 2048 3 2.0 fp16 <tag>` |\n| \u63a2\u9488\u5305 | `us4f_patch.py`'
b0 = '| \u547d\u4ee4 / \u63a2\u9488\u5305 | `US4_BD=<B> US4_VAR=<v> bash us4_case.sh inner <V> 75 32 2048 3 2.0 fp16 <tag>`\uff1b`us4f_patch.py`'
assert a0 in t
t = t.replace(a0, b0, 1)

# 2) §3：把第 3 条并入第 2 条
a1 = '\n3. **\u538b\u5b9e/\u843d\u76d8\u53ea\u5269 0.72**'
i = t.index(a1)
j = t.index('\n', i + 1)
t = t[:i] + '\uff1b' + t[i + len(a1) - len('\u538b\u5b9e/\u843d\u76d8\u53ea\u5269 0.72**'):j].lstrip('\n3. ') + t[j:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('LINES %d -> %d' % (n0, t.count('\n')))
