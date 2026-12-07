# -*- coding: utf-8 -*-
# 半开区间归属（零 Cast，字节数还降）：
#   恒等式  Mins(v-lo,0) + Mins(v-hi,0) < 0  <=>  lo <= v < hi
#     v<lo  => 首项<0            => 拒
#     lo<=v<hi => 首项=0、次项<0 => 收
#     v>=hi => 两项皆 0          => 拒
#   于是相邻两格共用端点 v==hi 时：左格拒、右格收 => 每条查询严格归属唯一一格（绝不漏、绝不重）。
#   原实现用的是 Mins(下界)+Maxs(上界)+EQ 判 0（闭区间），边界查询被两格同时收 => 双写同一输出行
#   => 结果依赖两核写入先后（同码多次跑读数不同），多出的 (qi,-1) 是对方那份残池。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()


def rep(old, new, cnt=1):
    global s
    assert s.count(old) == cnt, (s.count(old), old[:70])
    s = s.replace(old, new, cnt)


# ---- 0) 撤掉 grid-id 留下的 Cast 暂存与倒数常量 ----
rep('    LocalTensor<int32_t> qiL  {TPosition::VECCALC, 176640, QCAP};\n'
    '    LocalTensor<int32_t> icxA {TPosition::VECCALC, 136192, QCAP};\n'
    '    LocalTensor<int32_t> icyA {TPosition::VECCALC, 140288, QCAP};',
    '    LocalTensor<int32_t> qiL  {TPosition::VECCALC, 176640, QCAP};')
rep('    const float sw = cw * 0.125f, sh = rh * 0.2f;\n'
    '    const float ivsw = 8.0f / sw, ivsh = 5.0f / sh, ivx8 = 8.0f / cw, ivy5 = 5.0f / rh;',
    '    const float sw = cw * 0.125f, sh = rh * 0.2f;')

# ---- 1) 核级查询带：上界去掉 1e-7 收缩（半开判据已保证不重叠）----
rep('    const float qx1 = (col == 7) ? 3.0e38f : (X1 - cw * 1.0e-7f);',
    '    const float qx1 = (col == 7) ? 3.0e38f : X1;')
rep('    const float qy1 = (rw == 4) ? 3.0e38f : (Y1 - rh * 1.0e-7f);',
    '    const float qy1 = (rw == 4) ? 3.0e38f : Y1;')

# ---- 2) P3：半开判据 ----
rep('''        Adds(tA, ddx, -mnx, cnt); Muls(tA, tA, ivx8, cnt);
        Maxs(tA, tA, 0.0f, cnt); Mins(tA, tA, 9.0f, cnt);
        Adds(tB, ddy, -mny, cnt); Muls(tB, tB, ivy5, cnt);
        Maxs(tB, tB, 0.0f, cnt); Mins(tB, tB, 9.0f, cnt);
        Cast(icxA, tA, RoundMode::CAST_FLOOR, (uint32_t)cnt);
        Cast(icyA, tB, RoundMode::CAST_FLOOR, (uint32_t)cnt);
        Cast(tA, icxA, RoundMode::CAST_NONE, (uint32_t)cnt);
        Cast(tB, icyA, RoundMode::CAST_NONE, (uint32_t)cnt);
        Muls(tB, tB, 8.0f, cnt); Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, (float)bidI, CMPMODE::EQ, (uint32_t)cnt);''',
    '''        Adds(tA, ddx, -qx0, cnt); Mins(tA, tA, 0.0f, cnt);
        Adds(tB, ddx, -qx1, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy0, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        Adds(tB, ddy, -qy1, cnt); Mins(tB, tB, 0.0f, cnt);
        Add(tA, tA, tB, cnt);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::LT, (uint32_t)cnt);''')

# ---- 3) P5 子格：半开判据 + 首列/首行/末列/末行外推到无穷（与核级同理）----
rep('        const float cx0 = X0 + sw * (float)scx, cx1 = cx0 + sw;',
    '        const float cx0 = (scx == 0) ? -3.0e38f : (X0 + sw * (float)scx);\n'
    '        const float cx1 = (scx == 7) ? 3.0e38f : (cx0 + sw);')
rep('        const float cy0 = Y0 + sh * (float)scy, cy1 = cy0 + sh;',
    '        const float cy0 = (scy == 0) ? -3.0e38f : (Y0 + sh * (float)scy);\n'
    '        const float cy1 = (scy == 4) ? 3.0e38f : (cy0 + sh);')
rep('''        Adds(tA, qLx, -X0, nqc); Muls(tA, tA, ivsw, nqc);
        Maxs(tA, tA, 0.0f, nqc); Mins(tA, tA, 9.0f, nqc);
        Adds(tB, qLy, -Y0, nqc); Muls(tB, tB, ivsh, nqc);
        Maxs(tB, tB, 0.0f, nqc); Mins(tB, tB, 9.0f, nqc);
        Cast(icxA, tA, RoundMode::CAST_FLOOR, (uint32_t)nqc);
        Cast(icyA, tB, RoundMode::CAST_FLOOR, (uint32_t)nqc);
        Cast(tA, icxA, RoundMode::CAST_NONE, (uint32_t)nqc);
        Cast(tB, icyA, RoundMode::CAST_NONE, (uint32_t)nqc);
        Muls(tB, tB, 8.0f, nqc); Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, (float)s, CMPMODE::EQ, (uint32_t)nqc);''',
    '''        Adds(tA, qLx, -cx0, nqc); Mins(tA, tA, 0.0f, nqc);
        Adds(tB, qLx, -cx1, nqc); Mins(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy0, nqc); Mins(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        Adds(tB, qLy, -cy1, nqc); Mins(tB, tB, 0.0f, nqc);
        Add(tA, tA, tB, nqc);
        CompareScalar(u.msk, tA, 0.0f, CMPMODE::LT, (uint32_t)nqc);''')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('halfopen patched, %d B' % len(s.encode()))
