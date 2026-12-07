# -*- coding: utf-8 -*-
"""`build/c3_deep/V2264_VS_V2265.md` 的可复现对拍器。

用法：
    python -X utf8 -B build/c3_deep/_diff2.py            # 打 hunk map
    python -X utf8 -B build/c3_deep/_diff2.py -v 3       # 另外打印第 3 个 hunk 的正文

用途：把 `ops/radius/v2264-c3-stream` 与 `ops/radius/v2265-c5-postS-ign` 的
`op_kernel/radius.cpp` 逐行对拍，给出 14 个 hunk 的坐标，供人工判定「哪个 hunk 在 c3 路径上是活的」。
只读，不写任何文件。
"""
import difflib
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
A_PKG = os.path.join(ROOT, 'ops', 'radius', 'v2264-c3-stream', 'op_kernel', 'radius.cpp')
B_PKG = os.path.join(ROOT, 'ops', 'radius', 'v2265-c5-postS-ign', 'op_kernel', 'radius.cpp')


def load(p):
    with io.open(p, encoding='utf-8', newline='') as f:
        return f.read().split('\n')


def main(argv):
    a = load(A_PKG)
    b = load(B_PKG)
    print('v2264 : %d 行' % len(a))
    print('v2265 : %d 行' % len(b))
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    hunks = [x for x in sm.get_opcodes() if x[0] != 'equal']
    print('hunks : %d' % len(hunks))
    print('%3s %-8s %-22s %-22s %s' % ('#', 'tag', 'v2264', 'v2265', 'nl -/+'))
    for n, (tag, i1, i2, j1, j2) in enumerate(hunks, 1):
        print('%3d %-8s v2264[%5d:%5d] v2265[%5d:%5d] %d/%d'
              % (n, tag, i1 + 1, i2, j1 + 1, j2, i2 - i1, j2 - j1))
    want = []
    for k in argv[1:]:
        if k == '-v':
            continue
        want.append(int(k))
    for n in want:
        tag, i1, i2, j1, j2 = hunks[n - 1]
        print('\n===== hunk #%d (%s) v2264 侧 =====' % (n, tag))
        for i in range(i1, i2):
            print('A%5d| %s' % (i + 1, a[i].rstrip()[:150]))
        print('===== hunk #%d (%s) v2265 侧 =====' % (n, tag))
        for j in range(j1, j2):
            print('B%5d| %s' % (j + 1, b[j].rstrip()[:150]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
