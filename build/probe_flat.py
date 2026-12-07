# -*- coding: utf-8 -*-
# 探针：把 over 变成原因码(1..6)；在 bid 0 上逐子格记录 (nPool, poolJ<0 的个数)。
#   落盘只放在投票块（此时全核行写都已结束）：
#     每核 4 量 -> o0[200+4*bid .. 204+4*bid)
#     bid0 逐子格 2x40 -> o0[400 .. 480)
#   中间量存在 UB 空闲段 158720（160 int32）。
import io
import shutil
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
BAK = P + '.bakp'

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
rep('    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};',
    '    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 153600, 512};\n'
    '    LocalTensor<int32_t> pbA  {TPosition::VECCALC, 158720, 160};')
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

# ---- 逐子格统计（仅 bid 0，只存 UB）----
rep('        // 本子格的查询（矩形谓词）',
    '        if (bidI == 0) {\n'
    '            int32_t ngn = 0;\n'
    '            for (int32_t t = 0; t < nPool; ++t) {\n'
    '                if (poolJ.GetValue((uint32_t)t) < 0) { ++ngn; }\n'
    '            }\n'
    '            pbA.SetValue((uint32_t)(2 * s), nPool);\n'
    '            pbA.SetValue((uint32_t)(2 * s + 1), ngn);\n'
    '        }\n'
    '        // 本子格的查询（矩形谓词）')

# ---- 投票块：改成本核独占槽位落盘 ----
rep('    sv.SetValue((uint32_t)(40 + bidI), over ? (int64_t)1 : (int64_t)0);',
    '    sv.SetValue(200, (int64_t)nRes);\n'
    '    sv.SetValue(201, (int64_t)over);\n'
    '    sv.SetValue(202, (int64_t)nqc);\n'
    '    sv.SetValue(203, (int64_t)cw);\n'
    '    sv.SetValue((uint32_t)(40 + bidI), (int64_t)(over != 0 ? 1 : 0));')
rep('    DataCopy(gO0, sv[40], 40);',
    '    DataCopy(gO0, sv[40], 40);\n'
    '    DataCopy(gO0[(uint32_t)(200 + 4 * bidI)], sv[200], 4);\n'
    '    if (bidI == 0) {\n'
    '        for (int32_t t = 0; t < 80; ++t) { sv.SetValue((uint32_t)(200 + t), (int64_t)pbA.GetValue((uint32_t)t)); }\n'
    '        DataCopy(gO0[400], sv[200], 80);\n'
    '    }')
# 探针必须「永不回退老路」：否则老路径把整个输出重写，探针槽位被抹掉。
rep('    if (all) { return false; }\n    return true;', '    (void)all;\n    return true;   // 探针')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('probe patched, %d B' % len(s.encode()))
