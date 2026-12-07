# -*- coding: utf-8 -*-
# 一次性补丁：把 test_ubxband40.py 里的 FPGATE_LAND 定义去掉、并删掉命名空间分隔逻辑。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

old = "         '#ifndef FPGATE_LAND" + chr(10) + "#define FPGATE_LAND 8" + chr(10) + "#endif',"
print('fpgate block found:', s.count(old))
s = s.replace(old, "         '// [v2036 test-only] 不定义 FPGATE_LAND："
                   "build/v1978_all8/inc/kernel_operator.h 已提供那两条 Cast',", 1)

i = s.find('# ---- [v2036 test-only] 分隔匿名命名空间 ----')
j = s.find('# ---- 排序族调用式改名')
print('split block:', i, j)
if i >= 0 and j > i:
    s = s[:i] + s[j:]

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('written')
