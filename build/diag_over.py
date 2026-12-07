# -*- coding: utf-8 -*-
# 临时诊断：把 over 变成"原因码"，投票后不复原、不早退（永远 return true），
# 于是 out[0..40) 就是 40 核各自的原因码。跑完立刻用 radius.bak 还原。
import io
import shutil
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
BAK = P + '.bak'

if sys.argv[1:] and sys.argv[1] == 'restore':
    shutil.copyfile(BAK, P)
    print('restored %d B' % len(io.open(P, encoding='utf-8', newline='').read().encode()))
    raise SystemExit

shutil.copyfile(P, BAK)
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new, cnt)


rep('    bool over = false;   // 逐核溢出标记：只置位，末尾 40 核投票，绝不单独 return false',
    '    int32_t over = 0;    // 诊断码：0 正常 1=P2 2=P3 3=nqS 4=nPool 5=qi 6=qidx')
rep('if (qi < 0 || qi >= (int32_t)m) { over = true; continue; }',
    'if (qi < 0 || qi >= (int32_t)m) { over = 5; continue; }')
rep('if (qidx < 0 || qidx >= (int32_t)m) { over = true; continue; }',
    'if (qidx < 0 || qidx >= (int32_t)m) { over = 6; continue; }')
rep('if (nRes + cnt + 8 > RCAP) { over = true; continue; }',
    'if (nRes + cnt + 8 > RCAP) { over = 1; continue; }')
rep('if (nqc + cnt + 8 > QCAP) { over = true; continue; }',
    'if (nqc + cnt + 8 > QCAP) { over = 2; continue; }')
rep('if (nqS > QCAP) { over = true; continue; }', 'if (nqS > QCAP) { over = 3; continue; }')
rep('if (nPool > PP) { over = true; continue; }', 'if (nPool > PP) { over = 4; continue; }')
rep('over ? (int64_t)1 : (int64_t)0', '(int64_t)over')
rep('    if (all) { return false; }\n    return true;',
    '    (void)all;\n    return true;   // 诊断：不早退，保留原因码在 o0[0..40)')
# 不复原：去掉最后一次 DataCopy(gO0, sv, 40)
rep('    DataCopy(gO0, sv, 40);\n', '')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('diag patched, %d B' % len(s.encode()))
