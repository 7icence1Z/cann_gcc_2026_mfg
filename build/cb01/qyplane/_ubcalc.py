# -*- coding: utf-8 -*-
"""UB 布局实算：复刻 radius.cpp L958-991 的算术，给出四格的 ubEnd / wEnd / 槽位对齐实数。

为什么要单独算：NOTES §9 的"32 B 安全"必须给**实数**（槽基址、间距、ceil8(nq)*4 的上限），
而这些数只能从布局算术里来，不能从注释里引（L992-995 那三条注释里的 NB=4864/3840 是过期的）。
"""
import io

QM = 512          # GRID_QMAX
WSLOT = 4096


def lay(dd, fp16, nb, gm_plane=0):
    cur = 0
    lv = (((nb // 8) + 32) + 31) // 32 * 32
    r = {}
    def slot(name, nbytes):
        nonlocal cur
        r[name] = cur
        cur = (cur + nbytes + 63) & ~63
        return r[name]
    slot('oMK', lv)
    slot('oC0', nb * 4)
    slot('oC1', nb * 4)
    slot('oC2', (nb if dd == 3 else 1) * 4)
    slot('oD2', nb * 4)
    slot('oTT', nb * 4)
    slot('oIX', nb * 4)
    slot('oIXB', 0 if gm_plane else nb * 4)
    slot('oRAW', 0 if gm_plane else nb * dd * 4)
    slot('oRAWH', (nb * dd * 2) if (fp16 and not gm_plane) else 0)
    slot('oQY0', QM * 4)
    slot('oQY1', QM * 4)
    slot('oQY2', (QM if dd == 3 else 1) * 4)
    slot('oQCT', QM * 4)
    slot('oQFL', QM * 4)
    slot('oQYH0', (QM * 2) if fp16 else 0)
    slot('oQYH1', (QM * 2) if fp16 else 0)
    slot('oQYH2', (QM * 2) if (fp16 and dd == 3) else 0)
    ubend = cur
    ow0 = (ubend + 63) & ~63
    wend = ow0 + 2 * WSLOT * 8
    r['_ubEnd'] = ubend
    r['_wEnd'] = wend
    return r


CELLS = [
    ('c1', 3, False, 2048, 'D=3 fp32'),
    ('c2', 2, False, 512,  'D=2 fp32 k=32<64'),
    ('c7', 3, True,  2048, 'D=3 fp16'),
    ('c8', 2, True,  2048, 'D=2 fp16'),
]

print('== UB 布局实算（字节；父包无 oQYH*，等价于 FP16=false 时的 cur 不进位）==')
print('  格  D fp16  NB     oQY0   oQY1   oQY2   oQCT   oQFL   oQYH0  ubEnd      占比     wEnd       wOK')
for (nm, dd, f16, nb, note) in CELLS:
    a = lay(dd, f16, nb)
    # 父包 = 去掉 oQYH* 三行
    b = lay(dd, f16, nb)
    for k in ('oQYH0', 'oQYH1', 'oQYH2'):
        b[k] = b['_ubEnd']
    b['_ubEnd_b'] = b['oQYFL'] if False else None
    # 重算父包：把三个 oQYH 槽的字节数清零
    cur = 0
    lv = (((nb // 8) + 32) + 31) // 32 * 32
    pos = {}
    def s(name, nbytes):
        global cur
        pos[name] = cur
        cur = (cur + nbytes + 63) & ~63
    s('oMK', lv); s('oC0', nb*4); s('oC1', nb*4); s('oC2', (nb if dd == 3 else 1)*4)
    s('oD2', nb*4); s('oTT', nb*4); s('oIX', nb*4); s('oIXB', nb*4)
    s('oRAW', nb*dd*4); s('oRAWH', (nb*dd*2) if f16 else 0)
    s('oQY0', QM*4); s('oQY1', QM*4); s('oQY2', (QM if dd == 3 else 1)*4)
    s('oQCT', QM*4); s('oQFL', QM*4)
    ub_old = cur
    print('  %-3s %d %-4d %-5d %-6d %-6d %-6d %-6d %-6d %-6d %-10d %5.1f%%  %-9d %s' % (
        nm, dd, 1 if f16 else 0, nb, a['oQY0'], a['oQY1'], a['oQY2'], a['oQCT'], a['oQFL'],
        a['oQYH0'], a['_ubEnd'], 100.0 * a['_ubEnd'] / 196608.0, a['_wEnd'],
        'OK' if a['_wEnd'] <= 188 * 1024 else 'FAIL'))
    print('      %-38s 父包 ubEnd = %d  ⇒ delta = %+d B' % (note, ub_old, a['_ubEnd'] - ub_old))
    print('      槽间距: oQY0->oQY1 %d B, oQY1->oQY2 %d B, oQYH0->oQYH1 %d B, 全部 64 B 对齐: %s' % (
        a['oQY1'] - a['oQY0'], a['oQY2'] - a['oQY1'], a['oQYH1'] - a['oQYH0'],
        all(v % 64 == 0 for v in (a['oQY0'], a['oQY1'], a['oQY2'], a['oQYH0'], a['oQYH1'], a['oQYH2']))))

print('')
print('== 32 B 落盘上界：ceil8(nq)*4 vs 槽间距 2048 B (float) / 1024 B (half) ==')
for nq in (1, 2, 3, 4, 5, 7, 8, 9, 16, 511, 512):
    c8 = ((nq + 7) // 8) * 8
    print('  nq=%-4d ceil8=%-4d float 写 %4d B (<=2048: %s)   half 写 %4d B (<=1024: %s)   '
          '最坏落盘区间 float [%d,%d)' % (
              nq, c8, c8 * 4, 'Y' if c8 * 4 <= 2048 else 'N', c8 * 2,
              'Y' if c8 * 2 <= 1024 else 'N', (nq - 1) * 4 // 32 * 32, (nq - 1) * 4 // 32 * 32 + 32))
print('')
print('  结论：nq<=512 时 float 平面单槽 2048 B >= ceil8(nq)*4（nq=512 时恰好等于，'
      '最后一块 32 B 落盘覆盖 [2016,2048) 仍在槽内）')
print('        half 平面单槽 1024 B >= ceil8(nq)*2（nq=512 时恰好等于）')
print('        槽基址 64 B 对齐、间距 2048/1024 B ⇒ 任何 32 B 落盘都不跨槽。')
