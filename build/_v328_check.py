# -*- coding: utf-8 -*-
import io, sys, re
sys.stdout.reconfigure(encoding='utf-8')
A = r'D:\cann_gcc_2026_mfg\ops\radius\v327-vecgate3\op_kernel\radius.cpp'
B = r'D:\cann_gcc_2026_mfg\ops\radius\v328-vecgate-fp16\op_kernel\radius.cpp'
ta = io.open(A, 'rb').read().decode('utf-8').split('\n')
tb = io.open(B, 'rb').read().decode('utf-8').split('\n')

def region(lines, start_pat, end_pat):
    s = next(i for i, l in enumerate(lines) if start_pat in l)
    e = next(i for i in range(s, len(lines)) if end_pat in lines[i])
    return s, e

# v327 的 fp32 向量函数：从 'inline void RadiusVecGateScan(' 到该函数后第一个 '#endif' 前
sa, ea = region(ta, 'inline void RadiusVecGateScan(const RadiusCoreArgs', '#endif  // RADIUS_HAVE_VEC')
sb, eb = region(tb, 'inline void RadiusVecGateScan(const RadiusCoreArgs', 'inline void RadiusVecGateScanHalf(')
fa = ta[sa:ea]
fb = tb[sb:eb]
print('v327 fp32 向量段 行 %d..%d (%d 行)' % (sa+1, ea, len(fa)))
print('v328 fp32 向量段 行 %d..%d (%d 行)' % (sb+1, eb, len(fb)))
print('逐行相同?', fa == fb)
if fa != fb:
    import difflib
    d = list(difflib.unified_diff(fa, fb, lineterm='', n=1))[:60]
    print('\n'.join(d))

# half 版的门阈值
print('\n--- half 版 r2s / 阈值 ---')
for i, l in enumerate(tb[sb:eb+260], sb+1):
    if 'r2s' in l or 'r2 *' in l or '1.0' in l and 'r2' in l or 'CAST' in l or 'castN' in l:
        print('%d: %s' % (i, l.strip()))
