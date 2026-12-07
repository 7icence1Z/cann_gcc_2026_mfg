# -*- coding: utf-8 -*-
# v2277 修复：查询归属从「闭区间矩形谓词」改成「整数格号严格归属」。
#   闭区间 lo<=v<=hi 会让正好落在格边界上的查询同时满足相邻两格 => 双写同一输出行
#   => 结果依赖两核写入先后（实测同码多次跑读数不同），多出的 (qi,-1) 就是对方那份残池。
#   修法（lead 指定）：cx = clamp(floor((x-xmin)*iv)) / cy 同理，id = cy*8 + cx，只认 id == 目标。
#   pad 槽 (PSN=1e30) 钳到 9 号 bin => id >= 72 > 39，永不匹配真实 id，也不会误触 qi tripwire。
import io
import sys

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new, cnt)


if sys.argv[1:] and sys.argv[1] == 'restore':
    raise SystemExit

# ---- 1) 新增两个 int32 暂存（[136192,144384) 是 u.tmp 空区，合法）----
rep('    LocalTensor<int32_t> qiL  {TPosition::VECCALC, 176640, QCAP};',
    '    LocalTensor<int32_t> qiL  {TPosition::VECCALC, 176640, QCAP};\n'
    '    LocalTensor<int32_t> icxA {TPosition::VECCALC, 136192, QCAP};\n'
    '    LocalTensor<int32_t> icyA {TPosition::VECCALC, 140288, QCAP};')

# ---- 2) P3：核级归属改成整数格号 ----
rep('''        Adds(tA, ddx, -qx0, cnt); Mins(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -qx1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy0, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy1, cnt); Maxs(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)cnt);''',
    '''        Sub(tA, ddx, mnx, cnt); Muls(tA, tA, ivx8, cnt);
        Maxs(tA, tA, 0.0f, cnt); Mins(tA, tA, 9.0f, cnt);
        Sub(tB, ddy, mny, cnt); Muls(tB, tB, ivy5, cnt);
        Maxs(tB, tB, 0.0f, cnt); Mins(tB, tB, 9.0f, cnt);
        Cast(icxA, tA, RoundMode::CAST_FLOOR, (uint32_t)cnt);
        Cast(icyA, tB, RoundMode::CAST_FLOOR, (uint32_t)cnt);
        Cast(tA, icxA, RoundMode::CAST_NONE, (uint32_t)cnt);
        Cast(tB, icyA, RoundMode::CAST_NONE, (uint32_t)cnt);
        Muls(tB, tB, 8.0f, cnt); Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, (float)bidI, CMPMODE::EQ, (uint32_t)cnt);''')

# ---- 3) P5：子格级归属同样改整数格号 ----
rep('''        Adds(tA, qLx, -cx0, nqc); Mins(tA, tA, 0.0f, nqc);
        Adds(tB, qLx, -cx1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy0, nqc); Mins(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy1, nqc); Maxs(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::EQ, (uint32_t)nqc);''',
    '''        Sub(tA, qLx, X0, nqc); Muls(tA, tA, ivsw, nqc);
        Maxs(tA, tA, 0.0f, nqc); Mins(tA, tA, 9.0f, nqc);
        Sub(tB, qLy, Y0, nqc); Muls(tB, tB, ivsh, nqc);
        Maxs(tB, tB, 0.0f, nqc); Mins(tB, tB, 9.0f, nqc);
        Cast(icxA, tA, RoundMode::CAST_FLOOR, (uint32_t)nqc);
        Cast(icyA, tB, RoundMode::CAST_FLOOR, (uint32_t)nqc);
        Cast(tA, icxA, RoundMode::CAST_NONE, (uint32_t)nqc);
        Cast(tB, icyA, RoundMode::CAST_NONE, (uint32_t)nqc);
        Muls(tB, tB, 8.0f, nqc); Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, (float)s, CMPMODE::EQ, (uint32_t)nqc);''')

# ---- 4) 常量：格宽倒数 ----
rep('    const float sw = cw * 0.125f, sh = rh * 0.2f;',
    '    const float sw = cw * 0.125f, sh = rh * 0.2f;\n'
    '    const float ivsw = 8.0f / sw, ivsh = 5.0f / sh, ivx8 = 8.0f / cw, ivy5 = 5.0f / rh;')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('gridid patched, %d B' % len(s.encode()))
