# -*- coding: utf-8 -*-
import io, os, re, unicodedata
p = r"D:\cann_gcc_2026_mfg\build\research\eigh-distill\REPORT.md"
b = open(p, "rb").read()
t = b.decode("utf-8")
lines = t.split("\n")
out = []
out.append("bytes=%d lines=%d" % (len(b), len(lines)))
out.append("CRLF=%d CR=%d" % (b.count(b"\r\n"), b.count(b"\r")))
ctrl = [(i+1, hex(ord(c))) for i, ln in enumerate(lines) for c in ln if ord(c) < 0x20 and c != "\t"]
out.append("ctrl=%r" % (ctrl[:10],))
# non-CJK/latin-cyrillic check
bad = {}
for i, ln in enumerate(lines):
    for ch in ln:
        o = ord(ch)
        if o < 128: continue
        if 0x4E00 <= o <= 0x9FFF: continue
        if 0x3000 <= o <= 0x303F: continue
        if 0xFF00 <= o <= 0xFFEF: continue
        if o in (0x2014,0x2013,0x2018,0x2019,0x201C,0x201D,0x2026,0x00B7,0x2192,0x2264,0x2265,0x2260,0x00D7,0x221A,0x2500,0x251C,0x2514,0x2502,0x2503,0x2705,0x274C,0x26A0,0xFE0F,0x2B50,0x2605,0x2606,0x270F,0x1F4CC,0x1F519,0x1F6A8,0x1F525,0x1F4C9,0x1F9F3,0x1F4CB,0x1F9EA,0x1F50D,0x1F4C4,0x1F4C5):
            continue
        bad.setdefault((ch, hex(o)), []).append(i+1)
out.append("unexpected_chars=%d" % len(bad))
for k, v in list(bad.items())[:20]:
    out.append("  %r %s lines %s" % (k[0], k[1], v[:5]))
# headings
out.append("--- headings ---")
for i, ln in enumerate(lines):
    if ln.startswith("#"):
        out.append("%d: %s" % (i+1, ln[:90]))
# section count sanity
out.append("--- table rows=%d code fences=%d" % (sum(1 for ln in lines if ln.startswith("|")), t.count("```")))
open(r"D:\cann_gcc_2026_mfg\build\research\eigh-distill\verify_out.txt", "w", encoding="utf-8", newline="\n").write("\n".join(out))
print("done")
