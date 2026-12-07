# -*- coding: utf-8 -*-
# 一次性补丁 2：删掉 TU parts 里那行 `#define FPGATE_LAND 8`（文件文本里的 \n 是字面两字符）。
import io

P = r'D:\cann_gcc_2026_mfg\build\v2036_c6_ubxband\test_ubxband40.py'
s = io.open(P, encoding='utf-8', newline='').read()

i = s.find("'#ifndef FPGATE_LAND")
print('idx', i)
if i >= 0:
    j = s.find("',", i)
    print('element:', repr(s[i:j + 2]))
    s = s[:i] + "'// [v2036 test-only] 不定义 FPGATE_LAND——build/v1978_all8/inc/kernel_operator.h 已提供那两条 Cast'," + s[j + 2:]
    io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
    print('patched')
else:
    print('not found')
