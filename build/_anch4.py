import io, sys
sys.stdout.reconfigure(encoding='utf-8')
def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')
B = load('ops/radius/v1942-cells-novs/op_kernel/radius.cpp')
for i,l in enumerate(B,1):
    if 'armWorth' in l or 'RadiusQueryCells<DD' in l or 'RadiusRunSegVec' in l or 'RadiusSmallDirect<' in l or 'if constexpr (SMALL_US)' in l:
        print('%4d|%s' % (i,l))
