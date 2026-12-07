import io
import difflib

a = io.open(r'ops/radius/v1300-us4plana/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
b = io.open(r'ops/radius/v1310-c3slot/op_kernel/radius.cpp', encoding='utf-8', newline='').read().split('\n')
d = list(difflib.unified_diff(a, b, 'v1300', 'v1310', n=2, lineterm=''))
io.open(r'build/cb01/c3x2/_tmp_diff.txt', 'w', encoding='utf-8', newline='\n').write('\n'.join(d))
# non-comment changed lines = code tokens
code = [l for l in d if (l.startswith('+') or l.startswith('-')) and not l.startswith(('+++', '---'))
        and '//' not in l]
print('diff hunks lines', len(d))
print('CODE-LEVEL changed lines:')
for l in code:
    print(l.encode('utf-8', 'replace').decode('utf-8'))
