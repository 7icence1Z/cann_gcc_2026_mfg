import io, os
p = os.path.join(os.getcwd(), 'ops/radius/v2251-us4-noh5/op_kernel/radius.cpp')
L = io.open(p, 'r', encoding='utf-8', newline='').read().split('\n')
KEYS = ('for (', 'if (', 'if constexpr', '} else', 'Cast(', 'DataCopyPad(', 'PipeBarrier', 'SetFlag', 'WaitFlag',
        'GatherMask(', 'Duplicate(', 'CompareScalar(', 'return', 'qseg', 'MTE3', 'flush', 'SyncAll')
for i in range(2655, 2935):
    s = L[i-1]
    t = s.strip()
    if not t or t.startswith('//'): continue
    if not any(k in t for k in KEYS): continue
    ind = len(s) - len(s.lstrip())
    print('%4d d%-2d %s' % (i, ind, t[:150]))
