# -*- coding: utf-8 -*-
"""最小复现：g++ 编译含中文字面量的 printf，管道捕获后是否为合法 UTF-8？

结论用来判定 tools/pre_submit.py 的 S4 汇总正则为什么在中文 Windows 上匹配不到。
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CPP = os.path.join(HERE, 'enc_t.cpp')
EXE = os.path.join(HERE, 'enc_t.exe')

SRC = '#include <cstdio>\nint main(){printf("519 \u7528\u4f8b, 0 \u5904\u4e0d\u4e00\u81f4\\n");return 0;}\n'
with io.open(CPP, 'w', encoding='utf-8') as f:
    f.write(SRC)
p = subprocess.run(['g++', '-O1', '-o', EXE, CPP], capture_output=True, text=True)
if p.returncode != 0:
    print('compile fail', p.stderr[:400])
    sys.exit(2)

r = subprocess.run([EXE], capture_output=True)
b = r.stdout
print('raw bytes   :', b)
ok = True
try:
    print('as utf-8    :', b.decode('utf-8'))
except UnicodeDecodeError as e:
    ok = False
    print('as utf-8    : FAILED ->', e)
print('as gbk      :', end=' ')
try:
    print(b.decode('gbk'))
except UnicodeDecodeError as e:
    print('FAILED ->', e)

# 与 tools/pre_submit.py 完全相同的取法
import re
out_utf8 = b.decode('utf-8', errors='replace')
m = re.search(r'(\d+)\s*\u7528\u4f8b,\s*(\d+)\s*\u5904\u4e0d\u4e00\u81f4', out_utf8)
print('pre_submit regex on utf-8 decode :', m.group(0) if m else 'NO MATCH')
out_gbk = b.decode('gbk', errors='replace')
m2 = re.search(r'(\d+)\s*\u7528\u4f8b,\s*(\d+)\s*\u5904\u4e0d\u4e00\u81f4', out_gbk)
print('same regex on gbk decode         :', m2.group(0) if m2 else 'NO MATCH')
os.remove(CPP)
os.remove(EXE)
