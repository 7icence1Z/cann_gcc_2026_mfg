# -*- coding: utf-8 -*-
# 一次性补丁 4：修掉补丁 3 写坏的两处（换行字面量 + 重复的写文件块）。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
L = io.open(P, encoding='utf-8', newline='').read().split(chr(10))

# 行号（1-based）204..206 是被写坏的三个片段，204/211 之间还有重复的写文件块
assert L[203].strip() == "'#ifndef FPGATE_LAND", repr(L[203])
assert L[204].strip() == '#define FPGATE_LAND 8', repr(L[204])
print('L205', repr(L[205]))
L[203:206] = ["         '#ifndef FPGATE_LAND" + chr(92) + "n#define FPGATE_LAND 8" + chr(92) + "n#endif',"]

# 去掉重复的写文件块（保留一份）
txt = chr(10).join(L)
dup = ("with io.open(tu, 'w', encoding='utf-8', newline='\\n') as f:" + chr(10) +
       "    f.write('\\n'.join(parts))" + chr(10) +
       "with io.open(tu, 'w', encoding='utf-8', newline='\\n') as f:" + chr(10) +
       "    f.write('\\n'.join(parts))")
one = ("with io.open(tu, 'w', encoding='utf-8', newline='\\n') as f:" + chr(10) +
       "    f.write('\\n'.join(parts))")
print('dup found:', txt.count(dup))
txt = txt.replace(dup, one, 1)
io.open(P, 'w', encoding='utf-8', newline='\n').write(txt)
print('fixed')
