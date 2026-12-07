# -*- coding: utf-8 -*-
# 诊断 2：把每核 nRes / over / cw*1000 / spx*1000 写进 o0，直接看矩形是不是切成了 1/40。
import io
import shutil
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
BAK = P + '.bak2'

if sys.argv[1:] and sys.argv[1] == 'restore':
    shutil.copyfile(BAK, P)
    print('restored')
    raise SystemExit

shutil.copyfile(P, BAK)
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new, cnt)


rep('    bool over = false;', '    int32_t over = 0;')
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
rep('    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);',
    '    sv.SetValue((uint32_t)(40 + bidI), (int64_t)nRes);\n'
    '    sv.SetValue((uint32_t)(80 + bidI), (int64_t)over);\n'
    '    sv.SetValue((uint32_t)(120 + bidI), (int64_t)cw);\n'
    '    sv.SetValue((uint32_t)(160 + bidI), (int64_t)nqc);')
rep('    DataCopy(gO0, sv[40], 40);', '    DataCopy(gO0, sv[40], 200);')
rep('    if (all) { return false; }\n    return true;',
    '    (void)all;\n    return true;   // 诊断')
rep('    DataCopy(gO0, sv, 40);\n', '')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('diag2 patched')
