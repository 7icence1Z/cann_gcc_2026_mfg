#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""把 build/v2156/*.inc 的四块代码 spliced 进 ops/radius/v2156-c6-vec2d/op_kernel/radius.cpp。

唯一变量：`RadiusUbDirect` 内部。
  ① BLK-A（a_layout.inc）  —— 向量化 2D 网格建表 + 放宽摊销门（L3087 `PipeBarrier<PIPE_V>()` 之后）
  ② BLK-B（b_cellbatch.inc）—— 本组查询的 `qix/qiy` 批量向量化（L3113 之后）
  ③ BLK-C（c_scan.inc）    —— 3 y-row 合一的一趟扫描 + 无分桶快路（把 L3114..L3179 的预扫包进 else）
四块都只在 `RadiusUbDirect` 内部，其它函数一个字节不动。
"""
import hashlib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KER = os.path.join(ROOT, 'ops', 'radius', 'v2156-c6-vec2d', 'op_kernel', 'radius.cpp')
INC = os.path.join(ROOT, 'build', 'v2156')


def rd(p):
    with io.open(p, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def blk(name):
    s = rd(os.path.join(INC, name))
    if '\r' in s:
        raise SystemExit('ERR: %s contains CR' % name)
    return s


def main():
    src = rd(KER)
    if '\r' in src:
        raise SystemExit('ERR: kernel has CR before patch')
    md5_before = hashlib.md5(src.encode('utf-8')).hexdigest()
    orig = src

    A = blk('a_layout.inc')
    B = blk('b_cellbatch.inc')
    C = blk('c_scan.inc')

    # ---------- ① BLK-A：插在常量行号模板初始化之后、组循环之前 ----------
    a1_old = (
        "    for (int32_t r = 0; r < GRP; ++r) {\n"
        "        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);\n"
        "    }\n"
        "    PipeBarrier<PIPE_V>();\n"
        "\n"
        "    for (int64_t gb = 0; gb < nq; gb += GRP) {\n"
    )
    a1_new = (
        "    for (int32_t r = 0; r < GRP; ++r) {\n"
        "        Duplicate(tmpl[(uint32_t)(r * kpad)], r, (uint32_t)kpad);\n"
        "    }\n"
        "    PipeBarrier<PIPE_V>();\n"
        "\n"
        + A +
        "\n"
        "    for (int64_t gb = 0; gb < nq; gb += GRP) {\n"
    )
    if src.count(a1_old) != 1:
        raise SystemExit('ERR: anchor1 hit %d' % src.count(a1_old))
    src = src.replace(a1_old, a1_new, 1)

    # ---------- ② BLK-B：插在 rowI 模板落盘之后 ----------
    a4_old = (
        "        Adds(rowI, tmpl, (int32_t)qg, (uint32_t)(gn * kpad));\n"
        "        PipeBarrier<PIPE_V>();\n"
    )
    a4_new = a4_old + B
    if src.count(a4_old) != 1:
        raise SystemExit('ERR: anchor4 hit %d' % src.count(a4_old))
    src = src.replace(a4_old, a4_new, 1)

    # ---------- ③ 把原 8/4 批量预扫包进 else，前面挂 2D 网格臂 ----------
    a2_old = (
        "        //   ===== [v2000 \u00b7 \u552f\u4e00\u53d8\u91cf] `Tb = 8` \u6279\u91cf 512 \u6863\u65e9\u9000**\u9884\u626b** =====\n"
        "        uint32_t fastMask = 0u;\n"
        "        int64_t qb = 0;\n"
        "        for (; qb + 8 <= gn; qb += 8) {\n"
    )
    a2_new = (
        "        uint32_t fastMask = 0u;\n"
        "        int64_t qb = 0;\n"
        "        if (g2d) {\n"
        + C +
        "        } else {\n"
        "        //   ===== [v2000 \u00b7 \u552f\u4e00\u53d8\u91cf] `Tb = 8` \u6279\u91cf 512 \u6863\u65e9\u9000**\u9884\u626b** =====\n"
        "        for (; qb + 8 <= gn; qb += 8) {\n"
    )
    if src.count(a2_old) != 1:
        raise SystemExit('ERR: anchor2 hit %d' % src.count(a2_old))
    src = src.replace(a2_old, a2_new, 1)

    # ---------- ④ 关掉 else ----------
    a3_old = (
        "            fastMask |= (bmask4 << (uint32_t)qb);\n"
        "        }\n"
    )
    a3_new = (
        "            fastMask |= (bmask4 << (uint32_t)qb);\n"
        "        }\n"
        "        }   //   ---- [v2156] if (g2d) {2D \u7f51\u683c\u81c2} else {\u539f 8/4 \u6279\u91cf\u9884\u626b} \u7ed3\u675f ----\n"
    )
    if src.count(a3_old) != 1:
        raise SystemExit('ERR: anchor3 hit %d' % src.count(a3_old))
    src = src.replace(a3_old, a3_new, 1)

    if src == orig:
        raise SystemExit('ERR: nothing changed')

    with io.open(KER, 'w', encoding='utf-8', newline='\n') as f:
        f.write(src)

    data = io.open(KER, 'rb').read()
    print('patched  : %s' % KER)
    print('bytes    : %d -> %d  (+%d)' % (len(orig.encode('utf-8')), len(data), len(data) - len(orig.encode('utf-8'))))
    print('lines    : %d -> %d' % (orig.count('\n') + 1, data.count(b'\n') + 1))
    print('CRLF     : %d   (must be 0)' % data.count(b'\r\n'))
    print('bare CR  : %d   (must be 0)' % (data.count(b'\r') - data.count(b'\r\n')))
    print('md5      : %s' % hashlib.md5(data).hexdigest())
    print('md5_before: %s' % md5_before)


if __name__ == '__main__':
    main()
