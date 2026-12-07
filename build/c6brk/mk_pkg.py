# -*- coding: utf-8 -*-
"""v2595-c6gxw 建包 + 注释瘦身（只删「整行注释」，不动任何代码行）。

用法:
  python -B build/c6brk/mk_pkg.py --measure   # 只量：各文件整行注释字节
  python -B build/c6brk/mk_pkg.py --copy      # 从 v2571-yub 复制 4 文件 + NOTES 底稿
  python -B build/c6brk/mk_pkg.py --trim      # 在 v2595-c6gxw 内删整行注释
"""
import hashlib
import io
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, 'ops', 'radius', 'v2571-yub')
DST = os.path.join(ROOT, 'ops', 'radius', 'v2595-c6gxw')
FILES = [
    'op_kernel/radius.cpp',
    'op_host/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]


def read_text(path):
    with io.open(path, 'r', encoding='utf-8', newline='') as f:
        return f.read()


def write_text(path, text):
    with io.open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)


def stat(base):
    tot = 0
    rows = []
    for rel in FILES:
        p = os.path.join(base, rel.replace('/', os.sep))
        raw = open(p, 'rb').read()
        tot += len(raw)
        text = raw.decode('utf-8')
        lines = text.split('\n')
        cbytes = 0
        clines = 0
        for ln in lines:
            s = ln.strip()
            if s.startswith('//') or s.startswith('/*') or s.startswith('*'):
                cbytes += len(ln.encode('utf-8')) + 1
                clines += 1
        rows.append((rel, len(raw), raw.count(b'\r\n'), cbytes, clines))
    return tot, rows


def main(argv):
    mode = argv[1] if len(argv) > 1 else '--measure'
    if mode == '--copy':
        if os.path.isdir(DST):
            sys.exit('目标已存在: %s' % DST)
        os.makedirs(os.path.join(DST, 'op_kernel'))
        os.makedirs(os.path.join(DST, 'op_host'))
        for rel in FILES:
            shutil.copyfile(os.path.join(SRC, rel.replace('/', os.sep)),
                            os.path.join(DST, rel.replace('/', os.sep)))
        print('copied 4 files -> %s' % DST)
        return 0
    if mode == '--trim-blocks':
        # 只删「连续 >= 3 行的整行 // 注释块」：单/双行就地注释全部保留 ⇒ 代码可读性仍在。
        dropped = 0
        for rel in FILES:
            p = os.path.join(DST, rel.replace('/', os.sep))
            text = read_text(p)
            lines = text.split('\n')
            keep = [True] * len(lines)
            i = 0
            while i < len(lines):
                if lines[i].strip().startswith('//'):
                    j = i
                    while j < len(lines) and lines[j].strip().startswith('//'):
                        j += 1
                    if j - i >= 3:
                        for k in range(i, j):
                            keep[k] = False
                            dropped += len(lines[k].encode('utf-8')) + 1
                    i = j
                else:
                    i += 1
            out = [ln for ln, kp in zip(lines, keep) if kp]
            write_text(p, '\n'.join(out))
        print('trim-blocks: dropped %d B' % dropped)
    if mode == '--trim':
        kept = []
        dropped_b = 0
        for rel in FILES:
            p = os.path.join(DST, rel.replace('/', os.sep))
            text = read_text(p)
            out = []
            for ln in text.split('\n'):
                s = ln.strip()
                if s.startswith('//'):
                    dropped_b += len(ln.encode('utf-8')) + 1
                    continue
                out.append(ln)
            write_text(p, '\n'.join(out))
            kept.append(rel)
        print('trim: dropped %d B of whole-line // comments' % dropped_b)
    tot, rows = stat(DST if mode != '--measure' else SRC)
    print('base = %s' % (DST if mode != '--measure' else SRC))
    print('%-34s %9s %5s %9s %7s' % ('file', 'bytes', 'crlf', 'cmtB', 'cmtN'))
    for rel, n, crlf, cb, cn in rows:
        print('%-34s %9d %5d %9d %7d' % (rel, n, crlf, cb, cn))
    print('TOTAL = %d B (%.1f KB)  limit 399360  headroom %d' % (tot, tot / 1024.0, 399360 - tot))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
