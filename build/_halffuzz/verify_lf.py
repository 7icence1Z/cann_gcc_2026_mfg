#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build/_halffuzz/verify_lf.py —— 产物换行/控制字符自检（仓库纪律）。

判据（逐文件、按二进制读）：
  b'\\r\\n' 计数 == 0
  不存在 ord(c) < 0x20 且 c not in ('\\n','\\t') 的字符
  文件以 '\\n' 结尾
二进制产物（*.exe）跳过。

复算：python build/_halffuzz/verify_lf.py      （退出码 0 = 全部干净）
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SKIP_EXT = ('.exe',)


def main():
    names = sorted(os.listdir(HERE))
    bad = 0
    print('%-24s %10s %6s %6s %6s  %s' % ('file', 'bytes', 'CRLF', 'ctrl', 'ends', 'verdict'))
    print('-' * 78)
    for n in names:
        path = os.path.join(HERE, n)
        if not os.path.isfile(path) or n.lower().endswith(SKIP_EXT):
            continue
        with io.open(path, 'rb') as f:
            raw = f.read()
        n_crlf = raw.count(b'\r\n')
        try:
            txt = raw.decode('utf-8')
        except UnicodeDecodeError:
            print('%-24s %10d %6d %6s %6s  SKIP(not utf-8)' % (n, len(raw), n_crlf, '-', '-'))
            continue
        ctrl = [c for c in txt if ord(c) < 0x20 and c not in '\n\t']
        ends = txt.endswith('\n')
        ok = (n_crlf == 0) and not ctrl and ends
        if not ok:
            bad += 1
        print('%-24s %10d %6d %6d %6s  %s'
              % (n, len(raw), n_crlf, len(ctrl), 'LF' if ends else '**NO**',
                 'OK' if ok else '**FAIL**'))
    print('-' * 78)
    print('RESULT: %s (%d bad)' % ('OK' if bad == 0 else 'FAIL', bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
