import re, sys, difflib

def load(p):
    return open(p, 'r', encoding='utf-8', newline='').read()

def strip_comments(s):
    # remove // line comments and /* */ block comments, but keep strings (no strings in this file except error msgs)
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == '/' and i+1 < n and s[i+1] == '/':
            j = s.find('\n', i)
            if j < 0: j = n
            out.append(' ')
            i = j
        elif c == '/' and i+1 < n and s[i+1] == '*':
            j = s.find('*/', i+2)
            if j < 0: j = n
            out.append(' ')
            i = j+2
        else:
            out.append(c); i += 1
    return ''.join(out)

def norm(s):
    s = strip_comments(s)
    lines = [l.strip() for l in s.split('\n')]
    return [l for l in lines if l]

A = norm(load(r'ops/radius/v2328-us4-b10/op_kernel/radius.cpp'))
B = norm(load(r'ops/radius/v2335-us4-fma/op_kernel/radius.cpp'))
print('normalized lines A=%d B=%d' % (len(A), len(B)))
sm = difflib.SequenceMatcher(None, A, B, autojunk=False)
ops = [o for o in sm.get_opcodes() if o[0] != 'equal']
print('normalized hunks:', len(ops))
with open(r'build/v2427_c3restore/normdiff.txt','w',encoding='utf-8',newline='\n') as f:
    for tag,i1,i2,j1,j2 in ops:
        f.write('==== %s A[%d:%d] -> B[%d:%d]\n' % (tag,i1,i2,j1,j2))
        for l in A[i1:i2]: f.write('  - %s\n' % l)
        for l in B[j1:j2]: f.write('  + %s\n' % l)
print('wrote normdiff.txt')
