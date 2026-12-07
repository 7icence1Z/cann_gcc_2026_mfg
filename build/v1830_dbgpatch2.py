# -*- coding: utf-8 -*-
# 临时：把 Sid / 计数表通过"答案通道"吐出来（每个查询 kk 个值）
#   mode=sid  : 查询 q 的答案 = Sid[kk*q .. kk*q+kk) >> 2
#   mode=cnt  : 查询 q 的答案 = cnt0[...] / cap[...]（q<12 存 cnt0[2q],cnt0[2q+1]；q>=12 存 cap）
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
SRC = ROOT + r'\ops\radius\v1830-c6bin2\op_kernel\radius.cpp'
BAK = ROOT + r'\build\_bak_radius.cpp'
MODE = sys.argv[1] if len(sys.argv) > 1 else 'sid'

s = io.open(BAK, encoding='utf-8', newline='').read()

# 1) 在循环 2 之后保存计数（只 debug 版）
anchor2 = '''    // ===== 循环 3：落位'''
assert s.count(anchor2) == 1
if MODE == 'cnt':
    s = s.replace(anchor2, '''    int32_t cnt0[NB1];
    for (int32_t b = 0; b < (int32_t)NB1; ++b) { cnt0[b] = cntb[b]; }
''' + anchor2, 1)

anchor3 = '''    // ===== 循环 4：物化'''
assert s.count(anchor3) == 1
if MODE == 'cnt':
    s = s.replace(anchor3, '''    int32_t cap0[NB1];
    for (int32_t b = 0; b < (int32_t)NB1; ++b) { cap0[b] = basv[b + 1] - basv[b]; }
''' + anchor3, 1)

# 2) 查询体：把答案改成 dump
old = '''            const int64_t slot = qi * kk;'''
assert s.count(old) == 1
if MODE == 'sid':
    body = '''            for (int32_t c = 0; c < (int32_t)kk; ++c) {
                best[c] = (int64_t)(Sid.GetValue((uint32_t)((int32_t)q * (int32_t)kk + c)) >> 2);
            }
            nh = (int32_t)kk;
'''
elif MODE == 'kf':
    body = '''            for (int32_t c = 0; c < (int32_t)kk; ++c) {
                best[c] = (int64_t)kf.GetValue((uint32_t)((int32_t)q * (int32_t)kk + c));
            }
            nh = (int32_t)kk;
'''
else:
    body = '''            for (int32_t c = 0; c < (int32_t)kk; ++c) {
                const int32_t idx = (int32_t)q * (int32_t)kk + c;
                best[c] = (idx < 2 * (int32_t)NB1)
                        ? (int64_t)((idx < (int32_t)NB1) ? cnt0[idx] : cnt0[idx - (int32_t)NB1])
                        : (int64_t)(cap0[idx - 2 * (int32_t)NB1]);
            }
            nh = (int32_t)kk;
'''
s = s.replace(old, body + old, 1)
io.open(SRC, 'w', encoding='utf-8', newline='\n').write(s)
print('answer-dump installed: %s' % MODE)
