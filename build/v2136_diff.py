# -*- coding: utf-8 -*-
"""列出 v2125 → v2136 的逐行差异（唯一变量的证据），并做静态红线体检。
用法: python -X utf8 -B build/v2136_diff.py
"""
import difflib
import hashlib
import io
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = os.path.join(ROOT, 'ops', 'radius', 'v2125-us4-c8unlock-div32')
N = os.path.join(ROOT, 'ops', 'radius', 'v2136-c2-thin-unlock')
FILES = [
    ('op_kernel/radius.cpp', True),
    ('op_host/radius.cpp', False),
    ('op_kernel/radius_tiling.h', False),
    ('op_kernel/tiling_key_radius.h', False),
]


def main():
    tot = 0
    print('== 4 上传文件：血统 md5 / CRLF / 体积 ==')
    for rel, diffable in FILES:
        a = os.path.join(P, rel)
        b = os.path.join(N, rel)
        if not os.path.isfile(b):
            # 有的包把 tiling 头放 op_host/
            b2 = os.path.join(N, rel.replace('op_kernel/', 'op_host/'))
            b = b2 if os.path.isfile(b2) else b
        ba = open(a, 'rb').read()
        bb = open(b, 'rb').read()
        tot += len(bb)
        print('  %-28s %7d B  crlf=%d  md5=%s  %s'
              % (rel, len(bb), bb.count(b'\r\n'), hashlib.md5(bb).hexdigest(),
                 'IDENTICAL(逐字节未动)' if ba == bb else 'MODIFIED'))
    print('  合计 = %d B  (< 390000 ⇒ %s)' % (tot, 'OK' if tot < 390000 else 'FAIL'))

    print('\n== op_kernel/radius.cpp 逐行差异（唯一变量） ==')
    la = io.open(os.path.join(P, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
    lb = io.open(os.path.join(N, 'op_kernel/radius.cpp'), encoding='utf-8', newline='').read().split('\n')
    sm = difflib.SequenceMatcher(None, la, lb, autojunk=False)
    add = dele = 0
    hunks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            continue
        add += j2 - j1
        dele += i2 - i1
        hunks.append((tag, i1 + 1, i2 + 1, j1 + 1, j2 + 1))
    print('  父包 %d 行 → 本包 %d 行；新增 %d 行，删除 %d 行，%d 个差异块'
          % (len(la), len(lb), add, dele, len(hunks)))
    for (tag, i1, i2, j1, j2) in hunks:
        print('  --- %-8s 父 %d..%d  →  本包 %d..%d  (+%d/-%d)'
              % (tag, i1, i2 - 1, j1, j2 - 1, j2 - j1, i2 - i1))
        for t in range(j1, j2):
            ln = lb[t - 1]
            if ln.strip():
                print('      %5d| %s' % (t, ln[:150]))
        if tag == 'replace':
            print('      ---- 被替换掉的父包行 ----')
            for t in range(i1, i2):
                if la[t - 1].strip():
                    print('      %5d< %s' % (t, la[t - 1][:150]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
