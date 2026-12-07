# -*- coding: utf-8 -*-
"""v2229-t79-combo 合成工具：逐文件对比、逐 hunk 抽取、干净汇入。

用法：
    python -B -X utf8 build/v2229_t79/diff.py            # 只出账（写 _d*.txt）
    python -B -X utf8 build/v2229_t79/diff.py --apply    # 合成包并出账
"""
import difflib
import hashlib
import io
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = 'v2221-s4pack-c4dma'          # 合入底盘
C3 = 'v2226-c3-break'                # ① kernel: PACKV + CIDMOV + HISTSCAN
US4 = 'v2225-us4-lowb'               # ② host: SMALL_US 低 B
DST = 'v2229-t79-combo'
OUT = os.path.join(ROOT, 'build', 'v2229_t79')
FILES = ['op_host/radius.cpp', 'op_kernel/radius_tiling.h',
         'op_kernel/tiling_key_radius.h', 'op_kernel/radius.cpp']


def read(pkg, rel):
    p = os.path.join(OPS, pkg, rel.replace('/', os.sep))
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read()


def lines(t):
    return t.split('\n')


def hunks(a, b):
    """返回 [(a_lo, a_hi, b_lo, b_hi, plines)]，行号 0-based 半开区间。"""
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    out = []
    for tag, a0, a1, b0, b1 in sm.get_opcodes():
        if tag == 'equal':
            continue
        out.append((tag, a0, a1, b0, b1, b[b0:b1]))
    return out


def dump(name, base_text, new_text, tag_a, tag_b):
    a, b = lines(base_text), lines(new_text)
    hs = hunks(a, b)
    add = sum(h[4] - h[3] for h in hs)
    dele = sum(h[2] - h[1] for h in hs)
    buf = ['### %s -> %s   hunks=%d  +%d/-%d  bytes %d -> %d (%+d)'
           % (tag_a, tag_b, len(hs), add, dele,
              len(base_text.encode('utf-8')), len(new_text.encode('utf-8')),
              len(new_text.encode('utf-8')) - len(base_text.encode('utf-8'))), '']
    for tag, a0, a1, b0, b1, pl in hs:
        buf.append('--- hunk %s  基准 L%d..L%d  ->  新 L%d..L%d' % (tag, a0 + 1, a1, b0 + 1, b1))
        for i in range(max(a0 - 2, 0), min(a1 + 2, len(a) - 1)):
            buf.append('  %s%6d| %s' % ('  ' if not (a0 <= i < a1) else '- ', i + 1, a[i]))
        for i in range(b0, b1):
            buf.append('  + %6s| %s' % ('', pl[i - b0]))
        buf.append('')
    txt = '\n'.join(buf)
    with io.open(os.path.join(OUT, name), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('  %-22s hunks=%3d +%-4d -%-4d  %d -> %d (%+d B)'
          % (name, len(hs), add, dele, len(base_text.encode('utf-8')),
             len(new_text.encode('utf-8')),
             len(new_text.encode('utf-8')) - len(base_text.encode('utf-8'))))
    return hs


def main():
    os.makedirs(OUT, exist_ok=True)
    print('== 出账 ==')
    for rel in FILES:
        a, b, c = read(BASE, rel), read(C3, rel), read(US4, rel)
        if a != b:
            print('[① v2226]', rel)
            dump('_d2226_%s.txt' % rel.replace('/', '_'), a, b, BASE, C3)
        if a != c:
            print('[② v2225]', rel)
            dump('_d2225_%s.txt' % rel.replace('/', '_'), a, c, BASE, US4)
        if a == b == c:
            print('[相同]', rel)


if __name__ == '__main__':
    main()
