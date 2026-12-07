# -*- coding: utf-8 -*-
"""v2583-c3beat 修正 2：前筛命中才占槽（`++cntq` 必须进 if，否则假阳性留空洞、且 qct 虚高会提前 --remain 收敛）。

三处精确替换，全部带 count 断言；LF 写回；打印 bytes/lines/md5。
"""
import hashlib
import os
import sys

PKG = os.path.join('ops', 'radius', 'v2583-c3beat')
KER = os.path.join(PKG, 'op_kernel', 'radius.cpp')

OLD_TAIL = ('if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), '
            '(uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, '
            'a0, b0, a1, b1); } ++cntq;')
NEW_TAIL = ('if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), '
            '(uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, '
            'a0, b0, a1, b1); ++cntq; }')

OLD_ODD = ('if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), '
           '(uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, '
           'a0, b0, a1, b1); }\n                            ++cntq;')
NEW_ODD = ('if ((!hpOK) || RadiusBandHit<DD>(d2i, c0, c1, hpLoBits, (uint32_t)(g - nbase), '
           '(uint32_t)(g - nbase), a.r2, yy0, yy1)) { RadiusPut2(sk, a, qrow + cntq, qi, g, '
           'a0, b0, a1, b1); ++cntq; }')

with open(KER, 'rb') as f:
    raw = f.read()
txt = raw.decode('utf-8')
assert '\r' not in txt, 'bare CR in kernel'

n_tail = txt.count(OLD_TAIL)
n_odd = txt.count(OLD_ODD)
print('锚点 OLD_TAIL count = %d (期望 2)' % n_tail)
print('锚点 OLD_ODD  count = %d (期望 1)' % n_odd)
if n_tail != 2 or n_odd != 1:
    print('RESULT: ANCHOR MISMATCH')
    sys.exit(2)

if '--dry' in sys.argv:
    print(repr(NEW_TAIL))
    print(repr(NEW_ODD))
    print('RESULT: DRY OK')
    sys.exit(0)

txt = txt.replace(OLD_ODD, NEW_ODD)
txt = txt.replace(OLD_TAIL, NEW_TAIL)
assert txt.count(NEW_TAIL) == 3      # 两条成对 + 一条奇数尾（NEW_ODD 与 NEW_TAIL 同形）
assert txt.count('} ++cntq;') == 0
assert NEW_ODD in txt

ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
assert not ctrl, 'contraol char: %r' % ctrl[:5]
assert '\ufffd' not in txt
assert txt.count('{') == txt.count('}'), 'braces %d/%d' % (txt.count('{'), txt.count('}'))

with open(KER, 'wb') as f:
    f.write(txt.encode('utf-8'))
b = txt.encode('utf-8')
print('kernel %s  %d B  %d lines  md5 %s' % (KER, len(b), txt.count('\n'), hashlib.md5(b).hexdigest()))
print('RESULT: PATCH OK')
