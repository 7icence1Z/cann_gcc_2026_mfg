# -*- coding: utf-8 -*-
"""列出 v2047 门禁的 FP16_CASES（只读，不改冻结文件）。"""
import re

t = open('build/v2047_c3/test_c3_fp16.py', encoding='utf-8').read()
m = re.search(r'CASES\s*=\s*\[(.*?)\n\]', t, re.S)
body = m.group(1)
rows = re.findall(r"\(\s*'([^']+)'\s*,([^)]*)\)", body)
print('cases:', len(rows))
for nm, rest in rows:
    f = [x.strip() for x in rest.split(',')]
    print('%-24s n=%-6s m=%-6s d=%-2s k=%-4s r=%-8s f16=%-2s' %
          (nm, f[0], f[1], f[2], f[3], f[4], f[5]))
