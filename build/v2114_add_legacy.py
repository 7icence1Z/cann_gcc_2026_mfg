# -*- coding: utf-8 -*-
import io
P = 'D:/cann_gcc_2026_mfg/build/v2114_verify.py'
t = io.open(P, encoding='utf-8').read()
anchor = 'def main():'
legacy = '''
LEGACY = [  # 非 kAny 档（fp16 / D=3 / 父包旧形状）的回归集：期望值取父包设计（v2108 已冻结的那套）
    ('rg-c3-k24-m1024', 16384, 1024, 2, 24, 0.1260, 1, 1, 24, 576),
    ('rg-c4-k64',       20480, 22272, 2, 64, 0.1260, 0, 1, 32, 1024),
    ('rg-c4-k32-m8k',   16384, 8192, 2, 32, 0.1260, 0, 1, 32, 1024),
    ('rg-c5-d3-k64',    61440, 5120, 3, 64, 0.1000, 0, 1, 10, 1000),
    ('rg-c5-d3-f16',    61440, 5120, 3, 64, 0.1000, 1, 1, 10, 1000),
    ('rg-f16-k24-n8k',  8192, 32768, 2, 24, 0.1260, 1, 1, 32, 1024),
    ('fb-f16-k8',       8192, 32768, 2, 8, 0.1260, 1, 0, 0, 0),
    ('fb-d3-k8',        8192, 32768, 3, 8, 0.1260, 0, 0, 0, 0),
    ('fb-k5-f16',       4096, 32768, 2, 5, 0.1260, 1, 0, 0, 0),
    ('fb-k5-d3',        4096, 32768, 3, 5, 0.1260, 0, 0, 0, 0),
]


def legacy_cases():
    out = []
    for (nm, n, m, d, k, r, f16, hit, Gs, Cp) in LEGACY:
        out.append((nm, n, m, d, k, r, f16, 0, 0, 0, hit, Gs, Cp, -1, 'legacy', '-'))
    return out


'''
if t.count(anchor) != 1:
    raise SystemExit('anchor %d' % t.count(anchor))
t = t.replace(anchor, legacy + anchor)
old = '    cases = build_cases(full)'
new = '    cases = legacy_cases() if legacy else build_cases(full)\n    global legacy'
if t.count(old) != 1:
    raise SystemExit('cases anchor %d' % t.count(old))
t = t.replace(old, new)
old2 = "    full = '--full' in sys.argv"
new2 = "    full = '--full' in sys.argv\n    legacy = '--legacy' in sys.argv"
if t.count(old2) != 1:
    raise SystemExit('flag anchor %d' % t.count(old2))
t = t.replace(old2, new2)
io.open(P, 'w', encoding='utf-8', newline=chr(10)).write(t)
print('ok')