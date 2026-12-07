# -*- coding: utf-8 -*-
import io, re
p = 'build/_v2016_c6_ubdirect_case.py'
s = io.open(p, encoding='utf-8', newline='').read()
a = """        stat = ab.parse_stat(eI or '')
        gfull = stat.get('G_UD_FULL', -1); gsp = stat.get('G_UD_SPARSE', -1)"""
b = """        mm = re.search(r'G_UD_FULL=(\\d+) G_UD_SPARSE=(\\d+)', eI or '')
        gfull = int(mm.group(1)) if mm else -1
        gsp = int(mm.group(2)) if mm else -1"""
assert s.count(a) == 1
s = s.replace(a, b)
s = s.replace('import importlib.util, io, os, subprocess, sys, zlib', 'import importlib.util, io, os, re, subprocess, sys, zlib')
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok')
