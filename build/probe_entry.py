# -*- coding: utf-8 -*-
# 入口探针：在臂的最开头（紧跟 bnI/bidI/kk 声明、任何门之前）把形状/对齐量写进 o0[0..8)，
#   然后立刻 return true（全核一致、无 syncAll）。判定"臂有没有进来 + 各门输入"。
import io
import shutil
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
BAK = P + '.bake'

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


rep('    const int32_t bnI = (int32_t)a.bn, bidI = (int32_t)a.bid, kk = (int32_t)a.k;',
    '    const int32_t bnI = (int32_t)a.bn, bidI = (int32_t)a.bid, kk = (int32_t)a.k;\n'
    '    if (bidI == 0) {\n'
    '        GlobalTensor<int64_t> evg;\n'
    '        evg.SetGlobalBuffer(a.o0);\n'
    '        LocalTensor<int64_t> ev{TPosition::VECCALC, 144896, 16};\n'
    '        ev.SetValue(0, (int64_t)bnI);\n'
    '        ev.SetValue(1, (int64_t)kk);\n'
    '        ev.SetValue(2, (int64_t)a.n);\n'
    '        ev.SetValue(3, (int64_t)a.m);\n'
    '        ev.SetValue(4, (int64_t)((reinterpret_cast<uint64_t>(a.x) & 31u)));\n'
    '        ev.SetValue(5, (int64_t)((reinterpret_cast<uint64_t>(a.y) & 31u)));\n'
    '        ev.SetValue(6, (int64_t)(a.ignSame ? 1 : 0) + (int64_t)(a.seg ? 2 : 0));\n'
    '        ev.SetValue(7, (int64_t)777);\n'
    '        DataCopy(evg, ev, 8);\n'
    '        PipeBarrier<PIPE_ALL>();\n'
    '    }\n'
    '    return true;   // 入口探针：全核一致退出')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('entry probe patched, %d B' % len(s.encode()))
