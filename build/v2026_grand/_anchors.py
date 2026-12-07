# -*- coding: utf-8 -*-
import io
p = 'ops/radius/v2026-grand-us4-csr/op_kernel/radius.cpp'
ls = io.open(p, encoding='utf-8', newline='').read().split('\n')
pats = [
    '[v2023] `RadiusGlobalCSR`',
    'struct DevSyncAll',
    'if constexpr (!SMALL_US) {',
    '[v2020/v2026] 40 核全局 CSR',
    '#endif  // RADIUS_HAVE_VEC',
    '__aicore__ inline bool RadiusUbDirect',
    '// ======== [CORE-END] ========',
    'if (off == 0 && (kk & 7) == 0) {',
    '}  // namespace',
    'struct RadiusCsrUB',
]
for pt in pats:
    hits = [i + 1 for i, l in enumerate(ls) if pt in l]
    print('%-46s %s' % (pt[:46], hits))
print('total lines', len(ls))
