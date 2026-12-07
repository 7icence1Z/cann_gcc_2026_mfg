# -*- coding: utf-8 -*-
"""临时插桩 v4：每条写回腿打 tag（qi==3686）+ 每核选档。诊断完用 v2278_patch.py 重生成。"""
import io
import sys

KER = r'ops\radius\v2278-c6-rowdirect\op_kernel\radius.cpp'
src = io.open(KER, encoding='utf-8', newline='').read()
L = src.split('\n')


def dbg(t, guard, vals):
    return ('{ static int _d' + t + ' = 0; if (' + guard + ' && _d' + t + ' < 2) { ++_d' + t + '; '
            'fprintf(stderr, "@@' + t + ' %s kk=%d kk8=%d r32=", ' + vals + ', (int)kk, (int)kk8); '
            'for (int _t = 0; _t < kk8; ++_t) { fprintf(stderr, "%d,", (int)u.row32.GetValue((uint32_t)_t)); } '
            'fprintf(stderr, "\\n"); fflush(stderr); } }')


def insert_before(marker, put, must=None):
    idx = [i for i, l in enumerate(L) if marker in l]
    if not idx or (must is not None and len(idx) != must):
        print('!! marker %r count=%d' % (marker[:48], len(idx)))
        return False
    for k, i in enumerate(reversed(idx)):
        ind = L[i][:len(L[i]) - len(L[i].lstrip())]
        L.insert(i, ind + put(k))
    print('   ok %r x%d' % (marker[:40], len(idx)))
    return True


ok = True
ok &= insert_before('RADIUS_ROWSCAL(a.o1, (int64_t)qi * kk, u.row32',
                    lambda k: dbg('L1a%d' % k, '(int32_t)qi == 3686', '(int)qi'))
ok &= insert_before('RADIUS_ROWSCAL(a.o0, (q0 + tb + r2) * kk, u.row32',
                    lambda k: dbg('O0a%d' % k, '(int32_t)(q0 + tb + r2) == 3686', '(int)(q0 + tb + r2)'))
ok &= insert_before('DataCopyPad(gO1[(uint32_t)(qi * kk)], u.row64()',
                    lambda k: dbg('L1c%d' % k, '(int32_t)qi == 3686', '(int)qi'))
ok &= insert_before('DataCopyPad(gST[(uint32_t)(qi * rst)], u.row32',
                    lambda k: dbg('L1b%d' % k, '(int32_t)qi == 3686', '(int)qi'))
ok &= insert_before('    const bool kDir = kCanDirect && (!hInO1)',
                    lambda k: '{ static int _dp = 0; if (_dp < 40) { ++_dp; '
                    'fprintf(stderr, "@@PICK kScal=%d canD=%d kW=%d halo=%d m=%d n=%d k=%d\\n", '
                    '(int)kScal, (int)kCanDirect, (int)kW, (int)useHalo, (int)a.m, (int)a.n, (int)a.k); '
                    'fflush(stderr); } }', must=1)
if not ok:
    sys.exit(1)

src = '\n'.join(L)
if '#include <cstdio>' not in src:
    i = src.index('#include')
    src = src[:i] + '#include <cstdio>\n' + src[i:]
io.open(KER, 'w', encoding='utf-8', newline='\n').write(src)
print('INJ4 OK bytes=%d' % len(src.encode('utf-8')))
