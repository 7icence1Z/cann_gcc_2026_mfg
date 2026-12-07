# -*- coding: utf-8 -*-
"""由 v2411_byteid.py 克隆出 v2412_byteid.py（只在建包时用一次）。"""
import io

s = io.open(r'build/v2411_byteid.py', encoding='utf-8', newline='').read()
s = s.replace('v2411-c4hitrep', 'v2412-c6scalrep')
s = s.replace('v2411_byteid', 'v2412_byteid')
s = s.replace('v2411_base_out', 'v2412_base_out')
io.open(r'build/v2412_byteid.py', 'w', encoding='utf-8', newline='').write(s)
print('v2411' in s, len(s))
