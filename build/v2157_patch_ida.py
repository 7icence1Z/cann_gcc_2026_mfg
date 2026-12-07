# -*- coding: utf-8 -*-
"""v2157: move the plane-0 id cache from a stack array to a dead UB tensor (u.sramp)."""
import io
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.join(ROOT, 'ops', 'radius', os.environ.get('PKG', 'v2157-c6-csr-optc'),
                 'op_kernel', 'radius.cpp')
s = io.open(P, encoding='utf-8', newline='').read()

PAIRS = [
    ("                                        const int32_t *ida, const LocalTensor<int64_t> &src,",
     "                                        const LocalTensor<int32_t> &ida, const LocalTensor<int64_t> &src,"),
    ("        const int64_t rid = (int64_t)ida[(uint32_t)r2];",
     "        const int64_t rid = (int64_t)ida.GetValue((uint32_t)r2);"),
    ("        int32_t ida[64];                       // [v2157 \u00b7 KEYFIX4] \u6279\u5185\u300c\u884c -> \u5168\u5c40\u67e5\u8be2 id\u300d\uff0c`Cast` \u4e4b\u524d\u5c31\u6293\u597d\n",
     ""),
    ("                ida[r2] = (int32_t)qi;                               // \u884c\u53f7\u5148\u843d\u6808\uff1a\u5199\u5b8c `Cast` \u4e4b\u540e\u4e0d\u518d\u8bfb `u.qif`",
     "                u.sramp.SetValue((uint32_t)r2, (int32_t)qi);          // \u884c\u53f7\u5148\u843d UB\uff08\u4e0d\u7528\u6808\u6570\u7ec4\uff09\uff1a`Cast` \u4e4b\u540e\u518d\u8bfb"),
    ("RadiusRowWriteG0(gO0, a.o0, ida, u.row64(), nb, (int32_t)kk, (int32_t)kk8);",
     "RadiusRowWriteG0(gO0, a.o0, u.sramp, u.row64(), nb, (int32_t)kk, (int32_t)kk8);"),
]
for a, b in PAIRS:
    n = s.count(a)
    if n != 1:
        raise SystemExit('ANCHOR count=%d for %r' % (n, a[:60]))
    s = s.replace(a, b)
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('OK bytes=%d' % len(s))
