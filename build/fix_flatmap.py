# -*- coding: utf-8 -*-
# [v2277 FIX] 把 RadiusFlatIdx2 的张量声明换成一块无重叠的专用分区。
import io
import sys

ROOT = r'D:\cann_gcc_2026_mfg'
P = ROOT + r'\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()

head = '    LocalTensor<float> resX = u.ppx, resY = u.ppy;'
tail = '    const GatherMaskParams gp = {1, 1, 0, 0};'
i = s.index(head)
j = s.index(tail)
assert i < j

new = '''    // ================= [v2277 FIX] 本臂专用无重叠分区（DD==2）=================
    // 事故：`hblk` = {oPX, 8*1024} 横跨 32 768 B ⇒ **完全盖住 ppx+ppy**；
    //       `cidA..cidE` = {oPZ + k*pblk*4} ⇒ 盖住 ppz；`spB` 盖住 cAcc/qAcc。
    //       于是 P2 里 `resJ` 一写就把 `r8x/r8y` 坡道（= cidA/cidB）替换成**点号**，
    //       下一轮 `Gather` 拿点号当**字节偏移**去读 `u.raw` ⇒ 野读 ⇒ 0xC0000005（40 线程随机崩）。
    // 纪律：本臂只用自己的裸偏移，一个 `u.xxx` 命名平面都不用（本臂先跑，9 张表全死）。
    //   [0,      22528) r8x 512i | r8y 512i | idx0 512i | rampP 2048i | rampQ 2048i
    //   [30720,  32768) poolJ 512i
    //   [32768,  36864) selY  1024f
    //   [36864,  40960) qLx   1024f
    //   [40960,  45056) qLy   1024f
    //   [46080,  62464) resX  4096f
    //   [62464,  78848) resY  4096f
    //   [78848,  95232) resJ  4096i
    //   [95232, 103424) ddx   2048f      [103424, 111616) ddy 2048f
    //   [111616,119808) tA    2048f      [119808, 128000) tB  2048f
    //   [128000,136192) tC    2048f
    //   [144896,148992) rowI  1024i      [148992, 149504) gathJ 128i
    //   [172544,176640) selI  1024i      [176640, 180736) qiL  1024i
    //   [180736,182784) poolX  512f      [182784, 184832) poolY 512f
    //   [184832,188928) selX  1024f
    //   [163328,172544) **保留给 raw/halves**（RadiusCsrLoadPts 用），不许占。
    LocalTensor<int32_t> r8x  {TPosition::VECCALC, 0,      PBLK};
    LocalTensor<int32_t> r8y  {TPosition::VECCALC, PBLK * 4, PBLK};
    LocalTensor<int32_t> idx0 {TPosition::VECCALC, PBLK * 8, PBLK};
    LocalTensor<int32_t> rampP{TPosition::VECCALC, PBLK * 12, NB * PP};
    LocalTensor<int32_t> rampQ{TPosition::VECCALC, PBLK * 12 + NB * PP * 4, NB * PP};
    LocalTensor<int32_t> poolJ{TPosition::VECCALC, 30720, 512};
    LocalTensor<float>   selY {TPosition::VECCALC, 32768, QCAP};
    LocalTensor<float>   qLx  {TPosition::VECCALC, 36864, QCAP};
    LocalTensor<float>   qLy  {TPosition::VECCALC, 40960, QCAP};
    LocalTensor<float>   resX {TPosition::VECCALC, 46080, RCAP};
    LocalTensor<float>   resY {TPosition::VECCALC, 62464, RCAP};
    LocalTensor<int32_t> resJ {TPosition::VECCALC, 78848, RCAP};
    LocalTensor<float>   ddx  {TPosition::VECCALC, 95232, NB * PP};
    LocalTensor<float>   ddy  {TPosition::VECCALC, 103424, NB * PP};
    LocalTensor<float>   tA   {TPosition::VECCALC, 111616, RCAP};
    LocalTensor<float>   tB   {TPosition::VECCALC, 119808, RCAP};
    LocalTensor<float>   tC   {TPosition::VECCALC, 128000, NB * PP};
    LocalTensor<int32_t> rowI {TPosition::VECCALC, 144896, 1024};
    LocalTensor<int32_t> gathJ{TPosition::VECCALC, 148992, 128};
    LocalTensor<int32_t> selI {TPosition::VECCALC, 172544, QCAP};
    LocalTensor<int32_t> qiL  {TPosition::VECCALC, 176640, QCAP};
    LocalTensor<float>   poolX{TPosition::VECCALC, 180736, 512};
    LocalTensor<float>   poolY{TPosition::VECCALC, 182784, 512};
    LocalTensor<float>   selX {TPosition::VECCALC, 184832, QCAP};
'''
s = s[:i] + new + s[j:]

# 中途那句 gathJ 声明去掉（已在上面统一声明）
old_g = '    LocalTensor<int32_t> gathJ = u.row32[1024];\n'
assert s.count(old_g) == 1
s = s.replace(old_g, '', 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
b = s.encode('utf-8')
print('radius.cpp %d B  total %d  headroom %d' % (
    len(b), len(b) + 22801 + 1562 + 3430, 389000 - (len(b) + 22801 + 1562 + 3430)))
