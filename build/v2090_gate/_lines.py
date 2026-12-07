# -*- coding: utf-8 -*-
import io, re
P = 'ops/radius/v2090-f3-s24-scalar/op_kernel/radius.cpp'
L = io.open(P, encoding='utf-8', newline='').read().split('\n')

def find(sub, start=0, end=None):
    end = end or len(L)
    out = []
    for i in range(start, end):
        if sub in L[i]:
            out.append(i + 1)
    return out

print('static_assert ub        :', find('static_assert'))
print('ubEnd                   :', find('ubEnd'))
print('RadiusCsrCidPlanesF def :', find('inline void RadiusCsrCidPlanesF'))
print('RadiusCsrCidCombine def :', find('inline void RadiusCsrCidCombine'))
print('helper comment start    :', find('[v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\uff08\u5411\u91cf\u57df\uff09'))
print('RadiusCsrPrefixVec def  :', find('inline void RadiusCsrPrefixVec'))
print('K1 comment              :', find('[v2090 \u00b7 K1]'))
print('cidF/cidI aliases       :', find('LocalTensor<float> cidF = u.ppx'))
print('Combine call sites      :', find('RadiusCsrCidCombine<DD>('))
print('F3 stage2 pt comment    :', find('[v2090 \u00b7 F3] \u683c\u53f7\u5408\u6210\u642c\u8fdb\u5411\u91cf\u57df'))
print('F3 stage2 q comment     :', find('\u67e5\u8be2\u76f4\u65b9\u56fe\u540c\u4e00\u6761\u5411\u91cf\u7b97\u5f0f'))
print('K2 comment/decl         :', find('[v2090 \u00b7 K2]'), find('sOff[9]'), find('int32_t sOff[9];'))
print('K2 used loop            :', find('\u4ecd\u6309**\u9010\u683c**'))
print('F4 comment              :', find('[v2090 \u00b7 F4]'))
print('cidP cache reads        :', find('cidP.GetValue'))
d = find('DistanceOne')
for name, pat in [('stage2 pt loop head', 'for (int32_t t = 0; t < len; ++t) {'), ]:
    pass
# print K1 region and F3 alias region for confirmation
print('\n--- K1 region ---')
for i in range(3816, 3826):
    print('%5d| %s' % (i + 1, L[i]))
print('\n--- alias region ---')
for i in range(3842, 3850):
    print('%5d| %s' % (i + 1, L[i]))
print('\n--- stage2 query region ---')
for i in range(3876, 3890):
    print('%5d| %s' % (i + 1, L[i]))
print('\n--- K2 decl region ---')
for i in range(4122, 4134):
    print('%5d| %s' % (i + 1, L[i]))
print('\n--- F4 region ---')
for i in range(4570, 4600):
    print('%5d| %s' % (i + 1, L[i]))
