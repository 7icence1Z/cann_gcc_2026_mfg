# -*- coding: utf-8 -*-
import io
p = 'build/v1941_c6novs/test_v1941.py'
s = io.open(p, encoding='utf-8').read()

a = r"""    for m in re.finditer(r'constexpr uint32_t\s+(o\w+)\s*=\s*([^;]+);', src):"""
assert s.count(a) == 1
s = s.replace(a, r"""    for m in re.finditer(r'constexpr uint32_t\s+(o\w+|uEnd)\s*=\s*([^;]+);', src):""")

a = """    nxt = {'oMK': 'oC0', 'oC0': 'oC1', 'oC1': 'oD2', 'oD2': 'oTT', 'oTT': 'oIXI', 'oIXI': 'oO0I',
           'oO0I': 'oO1I', 'oO1I': 'oO0L', 'oO0L': 'oO1L', 'oO1L': 'oQY'}"""
assert s.count(a) == 1
s = s.replace(a, """    nxt = {'oMK': 'oC0', 'oC0': 'oC1', 'oC1': 'oD2', 'oD2': 'oTT', 'oTT': 'oIXI', 'oIXI': 'oO0I',
           'oO0I': 'oO1I', 'oO1I': 'oO0L', 'oO0L': 'oO1L', 'oO1L': 'oQY', 'oQY': 'uEnd'}""")

a = """    if env['oQY'] + 768 != uend:
        log('  E uEnd 与 oQY+768 不一致'); bad += 1"""
assert s.count(a) == 1
s = s.replace(a, """    if env['oQY'] + 768 != uend:
        log('  E uEnd(%d) 与 oQY+768(%d) 不一致' % (uend, env['oQY'] + 768)); bad += 1""")

a = """    for k in order:
        if env[k] % 32:"""
assert s.count(a) == 1
s = s.replace(a, """    for k in order:
        if k == 'uEnd':
            continue
        if env[k] % 32:""")

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
raw = open(p, 'rb').read()
print('bytes', len(raw), 'crlf', raw.count(b'\r\n'))
import py_compile
py_compile.compile(p, doraise=True)
print('compile ok')
