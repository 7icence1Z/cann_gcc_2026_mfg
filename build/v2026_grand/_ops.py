import sys, os, difflib, hashlib

def L(pkg):
    p = os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp')
    return open(p, 'r', encoding='utf-8', newline='').read()

a = L('v2019-c2logn-us4clean')
b = L('v2023-csr-turbo')
al, bl = a.split('\n'), b.split('\n')
sm = difflib.SequenceMatcher(a=al, b=bl, autojunk=False)
for tag, i1, i2, j1, j2 in sm.get_opcodes():
    if tag != 'equal':
        print(tag, 'a', i1 + 1, i2, 'b', j1 + 1, j2, 'nb', j2 - j1)
