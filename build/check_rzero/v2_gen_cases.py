# -*- coding: utf-8 -*-
"""V2 用例造件：r = 1e-30 / 1e-38 / 0 / 1e-3 四组最小用例（每组都含重合点与不重合点）。

格式 = build/genaudit/cases/*.txt 的 7 行格式（与 Genaudit / covermatrix 同一份）：
    line1: N M D K IGN DTYPE
    line2: R_HEX (float.hex())
    line3: BX BY
    line4: ptr_x[0..BX]
    line5: ptr_y[0..BY]
    line6: X_HEX  (小端 float32 原始字节的连续十六进制)
    line7: Y_HEX
r 先量化成 float32 再取 hex ⇒ C 端 `(float)strtod(...)` 与 numpy 端 `np.float32` 拿到同一批位。

只写 build/check_rzero/ 下的文件。
"""
import os
import struct

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, 'V2_cases')


def f32hex(v):
    return float(np.float32(v)).hex()


def hex32(pts):
    flat = [float(np.float32(v)) for p in pts for v in p]
    return struct.pack('<%df' % len(flat), *flat).hex()


def write(name, r, x, y, k, ign=0, px=None, py=None):
    n, m, d = len(x), len(y), len(x[0]) if x else 2
    px = px or [0, n]
    py = py or [0, m]
    lines = [
        '%d %d %d %d %d f32' % (n, m, d, k, ign),
        f32hex(r),
        '%d %d' % (len(px) - 1, len(py) - 1),
        ' '.join(str(v) for v in px) + ' ',
        ' '.join(str(v) for v in py) + ' ',
        hex32(x),
        hex32(y),
    ]
    p = os.path.join(CASES, name + '.txt')
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines) + '\n')
    return p, lines[0], lines[1]


def main():
    os.makedirs(CASES, exist_ok=True)
    # 重合点 (0,0) + 不重合点 (1,0)/(0,2)；单查询 y=[(0,0)]，bx=by=1 ⇒ 窗/剔除歧义全部隐形
    xy_dup = ([(0.0, 0.0), (1.0, 0.0), (0.0, 2.0)], [(0.0, 0.0)])
    # 只有不重合点：用来证明"补下溢保护"不会把远处点也吸进来
    xy_nodup = ([(1.0, 0.0), (0.0, 2.0)], [(0.0, 0.0)])
    # r=1e-3：d2 = 0 / 1e-8 / 1.0 / 2.5e-7 ⇒ 命中/命中/不命中/命中
    xy_small = ([(0.0, 0.0), (0.0001, 0.0), (1.0, 0.0), (0.0005, 0.0)], [(0.0, 0.0)])

    todo = [
        ('R1a_r1e-30_dup_nondup', 1e-30, xy_dup, 2),
        ('R1b_r1e-30_nodup', 1e-30, xy_nodup, 2),
        ('R2a_r1e-38_dup_nondup', 1e-38, xy_dup, 2),
        ('R2b_r1e-38_nodup', 1e-38, xy_nodup, 2),
        ('R3a_r0_dup_nondup', 0.0, xy_dup, 2),
        ('R3b_r0_nodup', 0.0, xy_nodup, 2),
        ('R4a_r1e-3_dup_scaled', 1e-3, xy_small, 4),
    ]
    idx = ['# file\tr_hex\thdr']
    for name, r, (x, y), k in todo:
        p, hdr, rh = write(name, r, x, y, k)
        idx.append('%s.txt\t%s\t%s' % (name, rh, hdr))
        print('%-24s %s r=%s' % (name, hdr, rh))
    with open(os.path.join(CASES, 'index.tsv'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(idx) + '\n')


if __name__ == '__main__':
    main()
