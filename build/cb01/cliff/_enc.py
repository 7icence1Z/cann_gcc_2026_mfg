import sys
from pathlib import Path
for n in ("PREMISES.md","NOTES.md","BOXINDEX.md"):
    p = Path(r"D:\cann_gcc_2026_mfg\build\cb01\cliff")/n
    raw = p.read_bytes(); t = raw.decode("utf-8")
    ctrl = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
    print("%-12s bytes=%6d lines=%4d CRLF=%d CR=%d ctrl=%d fffd=%d tail_nl=%s" % (
        n, len(raw), t.count("\n"), raw.count(b"\r\n"), raw.count(b"\r"),
        len(ctrl), t.count("\ufffd"), t.endswith("\n") and not t.endswith("\n\n")))
