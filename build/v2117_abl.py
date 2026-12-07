# -*- coding: utf-8 -*-
"""按阶段做计数器消融：把某一段的循环次数改成 0（语义故意破坏），
只看 DRV 的 PROBE 计数器差值 ⇒ 把 UB 标量访问 / lane / DMA 归到各阶段。
输出 build/v2117_probe_out/abl_*.cpp
"""
import io, os, sys
sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2116-t29-combo', 'op_kernel', 'radius.cpp')
OUT = os.path.join(ROOT, 'build', 'v2117_probe_out')
os.makedirs(OUT, exist_ok=True)
lines = io.open(SRC, encoding='utf-8', newline='').read().split('\n')
print('total lines', len(lines))

def patch(name, edits):
    L = list(lines)
    for (ln, old, new) in edits:
        i = ln - 1
        assert old in L[i], (name, ln, old, L[i])
        L[i] = L[i].replace(old, new)
    p = os.path.join(OUT, 'abl_%s.cpp' % name)
    io.open(p, 'w', encoding='utf-8', newline='\n').write('\n'.join(L))
    print('wrote', p, len(L))
    return p

# A: 阶段 4 的两个逐点内层循环体不执行（4408 / 4472 行）
patch('no_s4', [(4408, 'for (int32_t t = 0; t < len; ++t) {', 'for (int32_t t = 0; t < 0; ++t) {'),
                (4472, 'for (int32_t t = 0; t < len; ++t) {', 'for (int32_t t = 0; t < 0; ++t) {')])
# B: 阶段 5 的逐格循环一次都不进（4534 行）
patch('no_s5', [(4534, 'for (int32_t c = cB; c < cE; ++c) {', 'for (int32_t c = cE; c < cE; ++c) {')])
# C: 阶段 2 的逐点直方图（4214..4262 里两个内层循环）——先看 4214 附近
for i in range(4213, 4263):
    print(i+1, '|', lines[i])
