# -*- coding: utf-8 -*-
"""hypmatrix：补充用例（hostsim 那 519 条里 N 最大只有 999，且 N>=256 的只有 4 条，
必须自己造一批真能进向量门控的输入）。

覆盖目标（对应 16 格假设矩阵里那些"跟块/尾块/repeat 有关"的轴）：
  * n >= 256 的下界附近：255 / 256 / 257（门是 n>=256）
  * 尾块：n 不是 1024 的倍数（VEC_CH = 1024）
  * nq < VEC_QB(16) 与 nq > 16：m = 1 / 2 / 3 / 16 / 17 / 33
  * k 的门控分档：k = 1 / 2 / 4 / 31 / 64（host 的 qblk 门控在 k>=64 处分岔）
  * d = 2 / 3
  * r = 0（canScan=false，整段留空）/ 极小 / 中等 / 极大（r2 溢出成 inf）/ 1e30
  * ignSame = 0 / 1
  * 对照组：fp16 大 n（不进向量路径）、多批大 n（seg=true，不进向量路径）、n=255（差一点不进）
"""
import io
import os
import struct

import numpy as np

NL = chr(10)


def hexs(b):
    # 空缓冲（N=0 / M=0）必须写一个占位符 `-`，否则该字段变成"两个空格"
    # ⇒ 空白分词会把下一个 token 吃成 XHEX，级联错位、静默丢用例。
    return '-' if len(b) == 0 else ''.join('%02x' % v for v in b)


def emit(cases, path):
    out = []
    for c in cases:
        rb = struct.unpack('<I', struct.pack('<f', c['r']))[0]
        px = c['px']
        py = c['py']
        tok = [c['tag'], str(c['N']), str(c['M']), str(c['D']), str(c['K']), str(c['ign']),
               str(c['fp16']), '%08x' % rb, str(len(px) - 1), str(len(py) - 1)]
        tok += [str(v) for v in px] + [str(v) for v in py]
        tok += [hexs(c['xb']), hexs(c['yb'])]
        out.append(' '.join(tok))
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(NL.join(out) + NL)
    assert io.open(path, 'rb').read().count(b'\r\n') == 0


def main(path):
    rng = np.random.default_rng(20261120)
    cases = []

    def add(tag, n, m, d, k, r, ign=0, fp16=0, px=None, py=None, scale=2.0):
        if fp16:
            xb = rng.uniform(-scale, scale, size=(n, d)).astype(np.float16).tobytes()
            yb = rng.uniform(-scale, scale, size=(m, d)).astype(np.float16).tobytes()
        else:
            xb = rng.uniform(-scale, scale, size=(n, d)).astype(np.float32).tobytes()
            yb = rng.uniform(-scale, scale, size=(m, d)).astype(np.float32).tobytes()
        cases.append(dict(tag=tag, N=n, M=m, D=d, K=k, r=float(r), ign=ign, fp16=fp16,
                          px=px if px is not None else [0, n],
                          py=py if py is not None else [0, m],
                          xb=xb, yb=yb))

    # ---- 门控边界 ----
    for n in (255, 256, 257):
        add('supp-gate-n%d' % n, n, 3, 2, 8, 0.5)
    # ---- 尾块 / 非 1024 倍数 ----
    for n in (320, 512, 1023, 1025, 2048):
        add('supp-tail-n%d' % n, n, 3, 2, 8, 0.5)
    # ---- nq 与 VEC_QB=16 的关系 ----
    for m in (1, 2, 3, 16, 17, 33):
        add('supp-nq-m%d' % m, 1024, m, 2, 8, 0.5)
    # ---- K 档（host qblk 门控在 k>=64 分岔）----
    for k in (1, 2, 4, 31, 64):
        add('supp-k%d' % k, 1024, 17, 2, k, 0.5)
    # ---- 维度 ----
    add('supp-d3', 1024, 17, 3, 8, 0.5)
    add('supp-d3-big', 5000, 5, 3, 32, 0.3)
    # ---- 半径 ----
    for r in (0.0, 0.05, 0.3, 1.0, 3.0, 1e30):
        add('supp-r%g' % r, 1024, 17, 2, 8, r)
    # ---- 立即顶满 K（r 很大 ⇒ 块 0 就收满）----
    add('supp-fillfast', 1024, 17, 2, 4, 10.0)
    # ---- ignSame ----
    add('supp-ign1', 1024, 17, 2, 8, 0.5, ign=1)
    # ---- 大 m ----
    add('supp-m64', 4096, 64, 2, 8, 0.2)
    # ---- 对照组：不该进向量路径 ----
    add('supp-ctrl-fp16', 1024, 17, 2, 8, 0.5, fp16=1)
    add('supp-ctrl-by2', 1024, 8, 2, 8, 0.5, px=[0, 1024], py=[0, 4, 8])
    add('supp-ctrl-bx2', 1024, 8, 2, 8, 0.5, px=[0, 512, 1024], py=[0, 8])
    # ---- 题面样例（hostsim 的内置序列没把它交给 check）----
    cases.append(dict(tag='supp-stmt-sample', N=3, M=1, D=2, K=2, r=1.5, ign=0, fp16=0,
                      px=[0, 3], py=[0, 1],
                      xb=struct.pack('<6f', 0.0, 0.0, 1.0, 0.0, 5.0, 5.0),
                      yb=struct.pack('<2f', 0.0, 0.0)))
    emit(cases, path)
    print('[cases] supp=%d' % len(cases))
    return len(cases)


if __name__ == '__main__':
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else 'cases_supp.txt')
