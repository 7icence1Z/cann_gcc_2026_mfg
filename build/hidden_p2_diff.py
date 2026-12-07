import difflib, io, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
a = io.open('ops/radius/v324-nospin/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
b = io.open('ops/radius/v2601-hidden-p2/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
d = list(difflib.unified_diff(a, b, 'v324', 'v2601', lineterm='', n=2))
n = 0
for l in d:
    if l[:1] in '+-' and not l.startswith(('+++', '---')):
        n += 1
print('\n'.join(d))
print('--- changed lines:', n)
