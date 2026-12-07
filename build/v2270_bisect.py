# -*- coding: utf-8 -*-
# 二分：关掉 ②（gST 合并写），只留 ①（cnt 搭尾槽 + 阶段 6 尾槽取 cnt）
import io, sys
P = r'ops\radius\v2270-c6-batch\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
old = '                    if (kW && (!kScal)) {\n                        // [v2270] gST 合并写'
new = '                    if (false) {\n                        // [v2270] gST 合并写'
assert s.count(old) == 1
io.open(P, 'w', encoding='utf-8', newline='\n').write(s.replace(old, new))
print('BISECT: merge OFF')
