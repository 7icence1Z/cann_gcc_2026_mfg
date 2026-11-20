#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""生成两个小用例（.case.txt，格式与 tools/radius_hostsim.py --io-case 一致）。

只写 build/xcore/ 下的文件；不碰 ops/ 与 tools/。
用例格式（见 tools/radius_hostsim.py:606-614）:
    line1: N M D K IGN DTYPE
    line2: R_HEX
    line3: BX BY
    line4: ptr_x[0..BX]
    line5: ptr_y[0..BY]
    line6: X_HEX  (原始小端字节的连续十六进制)
    line7: Y_HEX
"""
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))


def f32hex(vals):
    b = b''.join(struct.pack('<f', float(v)) for v in vals)
    return b.hex()


def case_text(N, M, D, K, ign, r, bx, by, px, py, xs, ys):
    assert len(xs) == N * D, (len(xs), N * D)
    assert len(ys) == M * D, (len(ys), M * D)
    assert len(px) == bx + 1 and len(py) == by + 1
    lines = []
    lines.append('%d %d %d %d %d f32' % (N, M, D, K, ign))
    lines.append(float(r).hex())
    lines.append('%d %d' % (bx, by))
    lines.append(' '.join(str(v) for v in px))
    lines.append(' '.join(str(v) for v in py))
    lines.append(f32hex(xs))
    lines.append(f32hex(ys))
    return '\n'.join(lines) + '\n'


def grid3d(n, step):
    """生成 n 个点，落在 3 维网格上（间距 step）。"""
    out = []
    for i in range(n):
        out.extend([(i % 4) * step, ((i // 4) % 4) * step, ((i // 16) % 4) * step])
    return out


def grid2d(n, step):
    out = []
    for i in range(n):
        out.extend([(i % 8) * step, (i // 8) * step])
    return out


def main():
    # ---- 用例 A：单批（bx == by == 1），D=2，m=5。等价"用例 1 形态"。 ----
    N, M, D, K = 40, 5, 2, 4
    xs = grid2d(N, 0.25)
    ys = grid2d(M, 0.30)
    txt = case_text(N, M, D, K, 0, 1.0, 1, 1, [0, N], [0, M], xs, ys)
    p = os.path.join(HERE, 'caseA_m5_single.txt')
    open(p, 'w', encoding='utf-8', newline='\n').write(txt)
    print('wrote', p, len(txt), 'bytes')

    # ---- 用例 B：多批（bx == by == 3），D=3，m=7，ign=1 ⇒ seg = (bx>1) 打开 ----
    N, M, D, K = 24, 7, 3, 3
    xs = grid3d(N, 0.40)
    ys = grid3d(M, 0.55)
    px = [0, 8, 16, 24]
    py = [0, 2, 4, 7]
    txt = case_text(N, M, D, K, 1, 1.0, 3, 3, px, py, xs, ys)
    p = os.path.join(HERE, 'caseB_m7_multibatch.txt')
    open(p, 'w', encoding='utf-8', newline='\n').write(txt)
    print('wrote', p, len(txt), 'bytes')


if __name__ == '__main__':
    main()
