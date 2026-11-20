# -*- coding: utf-8 -*-
"""Create ops/radius/v202-localj from ops/radius/v202-faithful.

Only change: the five row1 hit writes in RadiusScanQuery become local indices
(j - xb).  xb == ptr_x[b] on every path that can emit a hit slot:
  - seg on  (bx > 1) and b < bx : xb = a.px[b]  (radius.cpp:227)
  - seg on  and b >= bx         : xb = 0 and xe = 0 => loop never runs, no hit
  - seg off (bx <= 1)           : xb = 0, single batch => ptr_x = [0, N]
Everything else is copied byte for byte.
"""
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'ops' / 'radius' / 'v202-faithful'
DST = ROOT / 'ops' / 'radius' / 'v202-localj'

FILES = [
    'CMakeLists.txt', 'README.md', 'NOTES.md',
    'op_host/CMakeLists.txt', 'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt', 'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h', 'op_kernel/tiling_key_radius.h',
]

REPL = [
    ('                    o1[slot + cnt] = j + 0;\n',
     '                    o1[slot + cnt] = j + 0 - xb;\n'),
    ('                    o1[slot + cnt] = j + 1;\n',
     '                    o1[slot + cnt] = j + 1 - xb;\n'),
    ('                    o1[slot + cnt] = j + 2;\n',
     '                    o1[slot + cnt] = j + 2 - xb;\n'),
    ('                    o1[slot + cnt] = j + 3;\n',
     '                    o1[slot + cnt] = j + 3 - xb;\n'),
    ('                    o1[slot + cnt] = j;\n',
     '                    o1[slot + cnt] = j - xb;\n'),
]


def main():
    if DST.exists():
        shutil.rmtree(DST)
    for f in FILES:
        s = SRC / f
        d = DST / f
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(s, d)          # byte copy, no newline translation

    kp = DST / 'op_kernel' / 'radius.cpp'
    base_text = (SRC / 'op_kernel' / 'radius.cpp').read_text(encoding='utf-8')
    text = base_text
    for old, new in REPL:
        n = text.count(old)
        assert n == 1, 'expected exactly 1 occurrence, got %d for %r' % (n, old)
        text = text.replace(old, new)
    with open(kp, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)

    # sanity: line-level diff is exactly the 5 intended lines
    bl = base_text.split('\n')
    nl = text.split('\n')
    assert len(bl) == len(nl), 'line count changed: %d -> %d' % (len(bl), len(nl))
    diffs = [(i + 1, a, b) for i, (a, b) in enumerate(zip(bl, nl)) if a != b]
    print('differing lines: %d' % len(diffs))
    for ln, a, b in diffs:
        print('  L%d' % ln)
        print('    - %s' % a.strip())
        print('    + %s' % b.strip())

    print('\nfiles:')
    for f in FILES:
        p = DST / f
        data = p.read_bytes()
        print('  %-34s %6d B  md5=%s  CRLF=%d' % (
            f, len(data), hashlib.md5(data).hexdigest(), data.count(b'\r\n')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
