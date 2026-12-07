# -*- coding: utf-8 -*-
import hashlib
import io
import os

for pkg in ['v717-spfix', 'v718-spbuild']:
    p = os.path.join('ops', 'radius', pkg, 'op_kernel', 'radius.cpp')
    raw = io.open(p, 'rb').read()
    txt = io.open(p, encoding='utf-8', newline='').read()
    L = txt.split('\n')
    print('=====', pkg, 'bytes', len(raw), 'md5', hashlib.md5(raw).hexdigest().upper(),
          'crlf', raw.count(b'\r\n'), 'lines', len(L))
    keys = ['SP_NSMAX =', 'SP_CEMAX =', 'SP_SCAN  =', 'SP_CH    =', 'if (a.n < 1024', 'if (a.k < 1',
            'if (!(a.r > 0', 'const uint32_t oX0', 'const uint32_t oSC', 'const uint32_t oRW',
            'const uint32_t oIX', 'const uint32_t ubEnd', 'Duplicate(x0all,',
            'WholeReduceMax(fA, x0all', 'WholeReduceMax(fC, fB', 'const uint32_t pf', 'Duplicate(fB[pf]',
            'float q0 =', 'if (cv > (int32_t)SP_CEMAX)', 'acc += ((cv + 7)', 'if (acc > 8704',
            'GatherMask(sidt[', 'GatherMask(hl, tabi', 'GatherMask(hl, sidt[', 'Gather(fB, x0all',
            'curt.GetValue((uint32_t)0) >= 0', 'RadiusPut(a.o0, a.o1, i * kk + cntq',
            '(int64_t)-1, (int64_t)-1', 'if (curt.GetValue((uint32_t)c) !=',
            'if (RadiusSpatialScan<DD>', '// `rw`/`ix` 已读完']
    for k in keys:
        hits = [i + 1 for i, l in enumerate(L) if k in l]
        print('  L%-14s %s' % (','.join(map(str, hits)) if hits else '--', k))
