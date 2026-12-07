# -*- coding: utf-8 -*-
"""v1640-cellsplit 的报账算盘：逐文件 md5/字节、CRLF、字面量体检、以及**四步**分数换算。

为什么单独成文：AGENTS §0.7(b)「报某某 µs ⇒ 多少分必须走完四步（比值 → ÷0.405465 → +1 → 100÷），
跳过任何一步都偏 15%」，而我在这一条上已错过三次 ⇒ 一律用脚本算，不手算。

用法: python -X utf8 -B build/roadc1640_report.py [包名]
"""
import hashlib
import io
import math
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..'))
argv = [a for a in sys.argv[1:] if not a.startswith('-')]
PKG = argv[0] if argv else 'v1640-cellsplit'
PD = os.path.join(ROOT, 'ops', 'radius', PKG)

LN15 = 0.405465
# `tbest` 真源 = python -B build\_read_shot.py 当场打印的那一套（此处仅抄录，不重读）
TBEST = [5.130, 4.527, 32.367, 85.356, 67.390, 38.860, 5.197, 4.660]
BASE = {'c4': 584.988, 'c5': 266.638}


def score(t, tb):
    r = t / tb
    a = math.log(r)
    b = a / LN15
    c = 1.0 + b
    d = 100.0 / c
    return r, a, b, c, d


def line(t, tb, tag):
    r, ln, q, p1, sc = score(t, tb)
    print('    %-22s %9.3f / %7.3f = %6.3f×  ln=%6.4f  /0.405465=%6.4f  +1=%6.4f  100÷=%7.3f'
          % (tag, t, tb, r, ln, q, p1, sc))
    return sc


def main():
    print('== %s · 文件体检 ==' % PKG)
    tot = 0
    for rel in ('NOTES.md', 'op_host/radius.cpp', 'op_kernel/radius.cpp',
                'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'):
        p = os.path.join(PD, rel.replace('/', os.sep))
        b = io.open(p, 'rb').read()
        tot += len(b)
        crlf = b.count(b'\r\n')
        print('  %-30s %8d B  md5 %s%s' % (rel, len(b),
              hashlib.md5(b).hexdigest().upper(), '   CRLF=%d' % crlf if crlf else ''))
    up = sum(os.path.getsize(os.path.join(PD, r.replace('/', os.sep)))
             for r in ('op_host/radius.cpp', 'op_kernel/radius.cpp',
                       'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h'))
    print('  5 文件合计 %d B ；**上传 4 文件** %d B（限 390000 B，余 %d）' % (tot, up, 390000 - up))

    src = io.open(os.path.join(PD, 'op_kernel', 'radius.cpp'), encoding='utf-8').read()
    bad = []
    for i, ln in enumerate(src.split('\n'), 1):
        if '(float)(' in ln.replace(' ', ''):
            bad.append((i, ln.strip()[:90]))
    print('  `(float)(` 字面量：%d 处%s' % (len(bad), '' if not bad else '  ← 需逐条核 unsigned'))
    for i, t in bad:
        print('      L%-5d %s' % (i, t))
    neg = [i for i, ln in enumerate(src.split('\n'), 1) if '\ufffd' in ln]
    print('  替换字符 U+FFFD：%d 处' % len(neg))

    print('')
    print('== 四步分数换算（tbest 抄录自 _read_shot.py：c4=%.3f  c5=%.3f）==' % (TBEST[3], TBEST[4]))
    sb4 = line(BASE['c4'], TBEST[3], 'c4 基线 584.988')
    sc4 = line(480.0, TBEST[3], 'c4 猜想A 480') if True else None
    print('    （c4 两档见下）')
    sc5 = line(BASE['c5'], TBEST[4], 'c5 基线 266.638')

    print('')
    print('== 各档 Δ 与均分 ==')
    rows = [
        ('c4', 584.988, TBEST[3], [401.0, 440.0, 480.0, 500.0]),
        ('c5', 266.638, TBEST[4], [151.0, 165.0, 185.0, 240.0]),
    ]
    base = {}
    for c, t0, tb, alts in rows:
        base[c] = score(t0, tb)[4]
        print('  %s 基线 %.3f ⇒ 分 %.3f' % (c, t0, base[c]))
        for a in alts:
            s = score(a, tb)[4]
            print('     → %7.1f µs ⇒ 分 %7.3f   Δ 单格 %+6.3f   Δ 均分 %+6.3f'
                  % (a, s, s - base[c], (s - base[c]) / 8.0))
    print('')
    print('  组合（c4 取 440、c5 取 165）：单格 %+.3f / %+.3f ⇒ 均分 %+.3f'
          % (score(440.0, TBEST[3])[4] - base['c4'], score(165.0, TBEST[4])[4] - base['c5'],
             ((score(440.0, TBEST[3])[4] - base['c4']) + (score(165.0, TBEST[4])[4] - base['c5'])) / 8.0))
    print('  保守端（c4 480、c5 185）：均分 %+.3f'
          % (((score(480.0, TBEST[3])[4] - base['c4']) + (score(185.0, TBEST[4])[4] - base['c5'])) / 8.0))
    print('  乐观端（c4 401、c5 151）：均分 %+.3f'
          % (((score(401.0, TBEST[3])[4] - base['c4']) + (score(151.0, TBEST[4])[4] - base['c5'])) / 8.0))
    return 0


sys.exit(main())
