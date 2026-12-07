#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932-c6-sort32 组装器（可重复执行，从**只读**基线 v1923-dma-tiling 重建自己的包内核）。

用法： python -X utf8 -B build/v1932_sort32/splice_v1932.py
产物： ops/radius/v1932-c6-sort32/op_kernel/radius.cpp  (UTF-8, LF-only)
只读源： ops/radius/v1923-dma-tiling/op_kernel/radius.cpp
只读片段： build/v1932_sort32/arm1932.inc
不碰任何既有包 / 冻结脚本 / 不跑 git 写操作。
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v1923-dma-tiling', 'op_kernel', 'radius.cpp')
ARM = os.path.join(ROOT, 'build', 'v1932_sort32', 'arm1932.inc')
DST = os.path.join(ROOT, 'ops', 'radius', 'v1932-c6-sort32', 'op_kernel', 'radius.cpp')

SWITCH = """#ifndef RADIUS_V1932
#if defined(V1932_OFF) && (V1932_OFF == 1)
#define RADIUS_V1932 0
#else
#define RADIUS_V1932 1
#endif
#endif
"""

ANCHOR_ARM = """    SetFlag<HardEvent::MTE3_V>(0);
    WaitFlag<HardEvent::MTE3_V>(0);
    return true;
}
#endif  // RADIUS_HAVE_VEC"""

ANCHOR_CALL = """    if constexpr (SMALL_US) {
        if (RadiusSmallDirect<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
"""

CALL = """    // [v1932-c6-sort32 · 本包唯一新增②] 算法族 1：2D 均匀栅格 + 硬件 Sort32/MrgSort
    //   fail-closed 分两段：查前闸（几何/容量/§9b）不过 ⇒ return false，GM 未写过；
    //   查中闸（循环内 G13/G15/§9b）不过 ⇒ return false，已写的行由原路逐槽位重写覆盖。
#if RADIUS_V1932
    if constexpr (!SMALL_US && DD == 2 && !FP16) {
        if (RadiusGrid2DSort32<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1)) { return; }
    }
#endif  // RADIUS_V1932
"""


def read(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def main():
    src = read(SRC)
    arm = read(ARM)
    assert '\r\n' not in src, 'source has CRLF'
    assert '\r\n' not in arm, 'arm has CRLF'
    if src.count(ANCHOR_ARM) != 1:
        sys.exit('ANCHOR_ARM count = %d (expect 1)' % src.count(ANCHOR_ARM))
    if src.count(ANCHOR_CALL) != 1:
        sys.exit('ANCHOR_CALL count = %d (expect 1)' % src.count(ANCHOR_CALL))
    # ⚠️ 插入点必须在 ANCHOR_ARM 之**后**：ANCHOR_ARM 的尾部是 `return true; }` + `#endif`，
    #   它属于 `RadiusSmallDirect` 的函数体 ⇒ 插在锚点**前面**会把整个臂定义塞进函数体内
    #   （实测报错：`a function-definition is not allowed here before '{' token`）。v1932 首版就踩了这个。
    out = src.replace(ANCHOR_ARM, ANCHOR_ARM + '\n\n' + SWITCH + '\n' + arm.rstrip('\n') + '\n')
    out = out.replace(ANCHOR_CALL, ANCHOR_CALL + CALL)
    assert '\r\n' not in out
    d = os.path.dirname(DST)
    if not os.path.isdir(d):
        os.makedirs(d)
    with io.open(DST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    n_lf = out.count('\n')
    n_crlf = out.count('\r\n')
    print('WROTE %s' % DST)
    print('  bytes=%d lines=%d crlf=%d' % (len(out.encode('utf-8')), n_lf, n_crlf))
    print('  RADIUS_V1932 block: %d' % out.count('RADIUS_V1932'))
    print('  arm marker        : %d' % out.count('v1932-c6-sort32'))
    assert n_crlf == 0
    print('RESULT: SPLICE OK')


if __name__ == '__main__':
    main()
