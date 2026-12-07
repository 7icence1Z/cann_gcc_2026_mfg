# -*- coding: utf-8 -*-
import io
def rd(p): return io.open(p, 'r', encoding='utf-8', newline='').read()
k72 = rd('ops/radius/v2072-t11-combo/op_kernel/radius.cpp')
k91 = rd('ops/radius/v2091-f1-qbt-csr/op_kernel/radius.cpp')
k94 = rd('ops/radius/v2094-us4-qvs-l1-fix/op_kernel/radius.cpp')
for name, k in (('v2072', k72), ('v2091', k91), ('v2094', k94)):
    print(name, 'RADIUS_PROBE=%d' % k.count('RADIUS_PROBE'),
          'RadiusProbeHook=%d' % k.count('RadiusProbeHook'),
          'QVPROBE=%d' % k.count('V2093_QVPROBE'),
          'TbB>4=%d' % k.count('if (TbB > 4)'),
          'nk2[4]=%d' % k.count('int32_t nk2[4];'))
print()
for a in ['                    int32_t nk2[4]; int32_t nkA[4];\n',
          '                    if (nb > 4) { nb = 4; }\n',
          '                if (TbB > 4) { TbB = 4; }\n',
          '                    PipeBarrier<PIPE_ALL>();          // S 写 `rw` / V 写 `row32` -> 读\n']:
    print(repr(a[:52]), 'v2072:', k72.count(a), 'v2091:', k91.count(a), 'v2094:', k94.count(a))
