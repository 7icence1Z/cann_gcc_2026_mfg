# -*- coding: utf-8 -*-
"""v379 体积账单：把新增行按 注释/代码 分类计数。"""
import difflib
import io
import sys
sys.stdout.reconfigure(encoding='utf-8')

A = io.open(r'ops\radius\v373-ntab\op_kernel\radius.cpp', encoding='utf-8', newline='').read().split('\n')
B = io.open(r'ops\radius\v379-c3pack\op_kernel\radius.cpp', encoding='utf-8', newline='').read().split('\n')
print('v373 lines %d  v379 lines %d' % (len(A), len(B)))


def is_cmt(s):
    s = s.strip()
    return s.startswith('//') or s.startswith('/*') or s.startswith('*') or s == ''


num = b = 0
for line in difflib.unified_diff(A, B, n=0, lineterm=''):
    if line.startswith('+') and not line.startswith('+++'):
        s = line[1:]
        if is_cmt(s):
            num += len(s) + 1
        else:
            b += len(s) + 1
print('新增注释行 %d B   新增代码行 %d B' % (num, b))
print('v373 bytes 98056  v379 bytes %d  (+%d)' % (98056 + num + b, num + b))
print('若注释全部搬去 NOTES.md: %+d B' % b)
