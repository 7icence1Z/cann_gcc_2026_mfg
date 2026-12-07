import io, re, sys, os
root = r'D:\cann_gcc_2026_mfg'
out = io.open(os.path.join(root, 'build', 'v2011_csr', '_probe.out'), 'w', encoding='utf-8', newline='\n')

def dump(rel, a, b):
    p = os.path.join(root, rel)
    L = io.open(p, encoding='utf-8', newline='').read().split('\n')
    out.write('==== %s L%d-%d (total %d) ====\n' % (rel, a, b, len(L)))
    for i in range(max(0, a-1), min(len(L), b)):
        out.write('%6d %s\n' % (i+1, L[i]))

def grep(rel, pat):
    p = os.path.join(root, rel)
    L = io.open(p, encoding='utf-8', newline='').read().split('\n')
    out.write('==== grep %s :: %s ====\n' % (rel, pat))
    rx = re.compile(pat)
    for i, l in enumerate(L):
        if rx.search(l):
            out.write('%6d %s\n' % (i+1, l.rstrip()[:200]))

dump('ops/radius/v794-cellsfill2/op_kernel/radius.cpp', 2480, 2560)
grep('ops/radius/v2010-all8-unblock/op_kernel/radius.cpp', r'RadiusQueryCells|RadiusRunRange|inline void Process|void Process|KERNEL_TASK|extern "C"|SyncAll|RadiusCellUB|RadiusGridScan<')
dump('ops/radius/v2010-all8-unblock/op_kernel/radius.cpp', 1700, 1760)
out.close()
print('OK')
