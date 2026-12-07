import sys

BASE = 'ops/radius/'
def read(p):
    return open(BASE + p, encoding='utf-8').read()

pk = {
    'v2026': 'v2026-grand-us4-csr/op_kernel/radius.cpp',
    'v2028': 'v2028-csr-plana/op_kernel/radius.cpp',
    'v2030': 'v2030-split-c2/op_kernel/radius.cpp',
}
t = {k: read(v) for k, v in pk.items()}

def fn(text, name):
    i = text.find(name)
    if i < 0:
        return None
    j = text.find('\n}\n', i)
    return text[i:j+3]

for k in pk:
    s = fn(t[k], '__aicore__ inline bool RadiusGlobalCSR')
    print(k, 'CSR len', len(s) if s else None)

# Where do v2030 and v2028 CSR differ?
import difflib
a = fn(t['v2030'], '__aicore__ inline bool RadiusGlobalCSR').splitlines()
b = fn(t['v2028'], '__aicore__ inline bool RadiusGlobalCSR').splitlines()
d = list(difflib.unified_diff(a, b, 'v2030', 'v2028', n=3, lineterm=''))
print('DIFF v2030 vs v2028 CSR lines:', len(d))
open('build/_v2031_csr_diff.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(d))
print('wrote build/_v2031_csr_diff.txt')

# also struct region
def ubstruct(text):
    i = text.find('struct RadiusCsrUB')
    j = text.find('\n};\n', i)
    return text[i:j+4]
ua = ubstruct(t['v2030']).splitlines()
ub = ubstruct(t['v2028']).splitlines()
d2 = list(difflib.unified_diff(ua, ub, 'v2030ub', 'v2028ub', n=3, lineterm=''))
print('UB struct diff lines', len(d2))
sys.stdout.write('\n'.join(d2))
