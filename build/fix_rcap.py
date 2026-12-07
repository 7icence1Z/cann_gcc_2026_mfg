# -*- coding: utf-8 -*-
# RCAP 1024 -> 2048：P2 的保守安检 `nRes + cnt + 8 > RCAP` 会把整块 512 全算进去，
# RCAP=1024 时 nRes>504 就误判溢出（实测 30/40 核被误判）。resX/resY/resJ 各占 16 KB，免费。
import io

P = r'D:\cann_gcc_2026_mfg\ops\radius\v2277-flat-idx\op_kernel\radius.cpp'
s = io.open(P, encoding='utf-8', newline='').read()
assert s.count('    const int32_t RCAP = 1024;') == 1
s = s.replace('    const int32_t RCAP = 2048;', '    const int32_t RCAP = 2048;')
s = s.replace('    const int32_t RCAP = 1024;',
              '    const int32_t RCAP = 2048;   // >= 1528 才不会让下面那句保守安检误报')
io.open(P, 'w', encoding='utf-8', newline='\n').write(s)
print('RCAP -> 2048, %d B' % len(s.encode()))
