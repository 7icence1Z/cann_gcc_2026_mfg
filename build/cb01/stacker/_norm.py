# -*- coding: utf-8 -*-
"""Force LF-only line endings on the deliverables and report LF/CRLF/ctrl/measure."""
import sys
from pathlib import Path

FILES = sys.argv[1:] or [
    "ops/radius/v1410-stack2/NOTES.md",
    "ops/radius/v1410-stack2/op_kernel/radius.cpp",
]

for f in FILES:
    p = Path(f)
    b = p.read_bytes()
    before_crlf = b.count(b"\r\n")
    t = b.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    p.write_bytes(t.encode("utf-8"))
    b2 = p.read_bytes()
    txt = b2.decode("utf-8")
    ctrl = [hex(ord(c)) for c in txt if ord(c) < 0x20 and c not in "\n\t"]
    cjk = sum(1 for c in txt if "\u4e00" <= c <= "\u9fff")
    print("%-46s bytes=%-8d lines=%-5d crlf(before)=%-3d crlf(now)=%d ctrl=%d cjk=%d"
          % (f, len(b2), b2.count(b"\n"), before_crlf, b2.count(b"\r\n"), len(ctrl), cjk))
