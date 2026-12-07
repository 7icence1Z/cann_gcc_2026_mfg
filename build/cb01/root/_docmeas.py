#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Doc integrity meter for root's own markdown docs.

Usage:  python -B build/cb01/root/_docmeas.py FACTS.md [AGENTS.md ...]

Prints bytes / lines / CRLF / md5 / crc32 / ctrl-chars, plus a heading
census for anything that looks like a section heading.  Read-only.
"""
import sys, hashlib, zlib, re, os

def measure(path):
    raw = open(path, 'rb').read()
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as e:
        print(f"{os.path.basename(path):24s} NOT-UTF8: {e}")
        return
    crlf = raw.count(b'\r\n')
    lines = text.count('\n') + (0 if text.endswith('\n') else 1)
    ctrl = [(i, c) for i, c in enumerate(text) if ord(c) < 0x20 and c not in '\n\t']
    md5 = hashlib.md5(raw).hexdigest().upper()
    crc = format(zlib.crc32(raw) & 0xFFFFFFFF, '08X')
    print(f"{os.path.basename(path):24s} bytes={len(raw)} lines={lines} "
          f"CRLF={crlf} md5={md5} crc32={crc} ctrl={len(ctrl)}")
    if ctrl:
        for i, c in ctrl[:10]:
            print(f"    ctrl at char {i}: 0x{ord(c):02X}")
    return text

def census(text):
    """Report duplicate / dislocated headings."""
    pats = [
        ('## SectionN', re.compile(r'^## (\d+)[.\-]', re.M)),
        ('SectDollar', re.compile(r'^#{2,3} §(\d+)', re.M)),
        ('HashN', re.compile(r'^# (\d+)\.', re.M)),
    ]
    for name, rx in pats:
        hits = [(m.start(), int(m.group(1))) for m in rx.finditer(text)]
        if not hits:
            continue
        nums = [n for _, n in hits]
        dupes = sorted({n for n in nums if nums.count(n) > 1})
        print(f"  {name}: {len(hits)} headings, max={max(nums)}, "
              f"dupes={dupes if dupes else 'none'}")
        # print the last few so the tail is always visible
        tail = hits[-4:]
        for pos, n in tail:
            print(f"    L{text.count(chr(10), 0, pos)+1}: -> {n}")

if __name__ == '__main__':
    args = sys.argv[1:] or ['FACTS.md']
    for a in args:
        t = measure(a)
        if t is not None:
            census(t)
        print()
