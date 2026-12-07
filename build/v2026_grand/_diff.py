import sys, os, difflib

def lines(pkg):
    p = os.path.join('ops/radius', pkg, 'op_kernel/radius.cpp')
    return open(p, 'r', encoding='utf-8', newline='').read().split('\n')

a_pkg, b_pkg, out = sys.argv[1], sys.argv[2], sys.argv[3]
a, b = lines(a_pkg), lines(b_pkg)
d = difflib.unified_diff(a, b, fromfile=a_pkg, tofile=b_pkg, lineterm='', n=int(sys.argv[4]) if len(sys.argv) > 4 else 3)
txt = '\n'.join(d)
open(out, 'w', encoding='utf-8', newline='\n').write(txt)
print(out, len(txt.split('\n')), 'diff lines', len(a), '->', len(b), 'src lines')
