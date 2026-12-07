#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""v1932 调试壳：把手臂区间内的每个 `return false;` 换成带 __LINE__ 的 trace 后重编。

用途：定位"手臂到底从哪一道闸回退"（本文件只写 build/v1932_sort32/**，不碰包本体）。
用法： python -X utf8 -B build/v1932_sort32/dbg_v1932.py [args...]
      args 原样透传给驱动（默认 "1 1"），例如 "1 1 0"。
"""
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_v1932_sort32 as T          # noqa: E402


def trace_one(hdr, tag, argv):
    tu = T.compose_tu(tag, '// trace')
    txt = T.rd(tu)
    i = txt.index('#if RADIUS_V1932\n// ===')
    j = txt.index('#endif  // RADIUS_V1932', i)
    body = txt[i:j]
    n = body.count('return false;')
    body2 = body.replace('return false;',
                         '{ fprintf(stderr, "BAIL %d\\n", __LINE__); return false; }')
    out = txt[:i] + body2 + txt[j:]
    tu2 = os.path.join(T.RUN, '_tu_%s_dbg.cpp' % tag)
    with io.open(tu2, 'w', encoding='utf-8', newline='\n') as f:
        f.write(out)
    exe = os.path.join(T.RUN, '_%s_dbg.exe' % tag)
    T.build(tu2, exe)
    cf = os.path.join(T.RUN, '_case.txt')
    of = os.path.join(T.RUN, '_o_dbg.txt')
    p = subprocess.run([exe, cf, of, '1'] + argv, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    print('=== %s argv=%s  (return false sites: %d)' % (tag, argv, n))
    lines = [l for l in (p.stderr or '').split('\n')
             if l.startswith('BAIL') or l.startswith('BLK') or l.startswith('ST4')]
    for l in lines:
        print('   ' + l)


def main():
    argv = sys.argv[1:] if len(sys.argv) > 1 else ['1', '1']
    trace_one(None, 'on', argv)


if __name__ == '__main__':
    main()
