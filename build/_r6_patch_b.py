# -*- coding: utf-8 -*-
"""v379 round-2 patch B: gate DMA on 64B row stride + add saturated matrix mode."""
import pathlib

p = pathlib.Path('build/_r6_mkv379.py')
s = p.read_text(encoding='utf-8')
old = 'const bool p6Dma = (kk >= 64) && (kk <= (int64_t)P6_TCH) && ((kk & 3) == 0);'
new = """// [v379 · 真机硬条件] 行跨步必须是 64 B 整数倍（kk%8==0）才允许走后缀 DMA。
                //   实测（(256,75) x hits~3，64 B 吸附那一版）：
                //     k=64 / 96 / 128 (kk%8==0) => mis=0；k=68 / 100 (kk%8!=0) => mis=372 / 360。
                //   病象固定：每条查询的 DMA 窗口两端各丢一个 64 B 网格单元（4 槽），
                //   空洞恒为 [hd, hd+4) 与 [tl-4, tl)。=> 硬件把落盘网格锚在**每行行首**
                //   （a.o0 + i*kk*8）；行跨步非 64 B 整数倍时行相位逐行漂移，
                //   绝对地址吸附公式与硬件锚点不再一致；行跨步对齐时两者恒等 => mis=0。
                const bool p6Dma = (kk >= 64) && (kk <= (int64_t)P6_TCH) && ((kk & 7) == 0);"""
assert old in s, 'gate anchor missing'
s = s.replace(old, new)
p.write_text(s, encoding='utf-8')
print('gate patched')

d = pathlib.Path('build/devlab/research/c6/driver.cpp')
t = d.read_text(encoding='utf-8')
a = 'int hs[] = {0, 3, 12, 40};'
b = ('int hs[] = {0, 3, 12, 40};\n'
     '        if (strcmp(argv[1], "mx2") == 0) { ks[0] = 64; ks[1] = 128; hs[0] = 100; hs[1] = 200; }\n'
     '        if (strcmp(argv[1], "mx3") == 0) { ks[0] = 64; ks[1] = 68; ks[2] = 100; hs[0] = 3; hs[1] = 3; hs[2] = 3; }')
assert a in t, 'driver anchor missing'
t = t.replace(a, b, 1)
d.write_text(t, encoding='utf-8')
print('driver mx2/mx3 added')
