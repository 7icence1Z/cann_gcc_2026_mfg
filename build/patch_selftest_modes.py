# -*- coding: utf-8 -*-
"""给 build/radius_selftest.py 加 5/6/7 三种期望模式（恒空 / 溢出即空 / attr 为真即空）。"""
import io
import re

P = 'build/radius_selftest.py'
s = io.open(P, encoding='utf-8').read()

pairs = [
    ('static const char *MNAME[5] = {"\u672bK(j\u5347\u5e8f)", "\u6700\u8fd1K(d2\u5e8f)", '
     '"\u9608\u503c<\u7b2cK\u540d", "\u9996K=v12", "\u6700\u8fd1K(j\u5e8f)=v13"};',
     'static const char *MNAME[8] = {"\u672bK(j\u5347\u5e8f)", "\u6700\u8fd1K(d2\u5e8f)", '
     '"\u9608\u503c<\u7b2cK\u540d", "\u9996K=v15", "\u6700\u8fd1K(j\u5e8f)=v13", '
     '"\u6052\u7a7a(-1)", "\u6ea2\u51fa\u5373\u7a7a=v17c", "attr\u4e3a\u771f\u5373\u7a7a=v17a"};'),
    ('expect_mode(m, hits[(size_t)i], c.K)',
     'expect_mode(m, hits[(size_t)i], c.K, c.ign)'),
    ('std::vector<std::vector<int64_t> > exp5[5];',
     'std::vector<std::vector<int64_t> > exp5[8];'),
    ('exp5[m].resize((size_t)c.M);', 'exp5[m].resize((size_t)c.M);'),
    ('for (int m = 1; m < 5; ++m) {',
     'for (int m = 1; m < 8; ++m) {\n'
     '                if (m == 5) continue;   // \u6052\u7a7a\u6a21\u5f0f\u4e0e\u5176\u5b83\u6a21\u5f0f\u672c\u5c31\u4e0d\u540c'),
    ('int bad[5] = {0, 0, 0, 0, 0};', 'int bad[8] = {0, 0, 0, 0, 0, 0, 0, 0};'),
    ('    int64_t unsat_slots = 0, unsat_bad12 = 0;',
     '    int64_t unsat_slots = 0, unsat_bad12 = 0;\n'
     '    const bool check_u12 = (want_mode != 5 && want_mode != 7);'),
    ('if (p0[i * c.K + s] != w0 || p1[i * c.K + s] != w1) ++unsat_bad12;',
     'if (check_u12 && (p0[i * c.K + s] != w0 || p1[i * c.K + s] != w1)) ++unsat_bad12;'),
    ('const int nModes = 5;', 'const int nModes = 8;'),
]

for a, b in pairs:
    if a != b and a not in s:
        raise SystemExit('MISS: ' + a[:90])
    s = s.replace(a, b, 1)

# 所有剩余 'm < 5; ++m' 的循环上界都改成 8
n = len(re.findall(r'm < 5; \+\+m', s))
s = re.sub(r'm < 5; \+\+m', 'm < 8; ++m', s)
print('loop bounds raised:', n)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('patched ok')
