import io, os
root = r'D:\cann_gcc_2026_mfg'
out = io.open(os.path.join(root, 'build', 'v2011_csr', '_probe2.out'), 'w', encoding='utf-8', newline='\n')

def dump(rel, a, b):
    p = os.path.join(root, rel)
    L = io.open(p, encoding='utf-8', newline='').read().split('\n')
    out.write('==== %s L%d-%d (total %d) ====\n' % (rel, a, b, len(L)))
    for i in range(max(0, a-1), min(len(L), b)):
        out.write('%6d %s\n' % (i+1, L[i]))

dump('ops/radius/v2010-all8-unblock/op_kernel/radius.cpp', 4180, 4420)
dump('ops/radius/v2010-all8-unblock/op_kernel/radius.cpp', 2590, 2670)
out.close()
print('OK')
