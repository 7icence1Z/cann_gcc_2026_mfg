# -*- coding: utf-8 -*-
import hashlib
import pathlib

for p in [r"build\c6own\REPORT.md", r"build\c6own\step0_search.py",
          r"build\c6own\FOLD_VERDICT.md", r"build\c6own\V2457_REPORT.md",
          r"build\c6own\bd8_bn.py", r"build\c6own\bd8_math.py",
          r"build\c6own\check_pkg.py", r"build\c6own\diff_pkg.py",
          r"build\c6own\C6_FIXED_VS_M.md",
          r"ops\radius\v2457-bd8\NOTES.md"]:
    b = pathlib.Path(p).read_bytes()
    t = b.decode("utf-8")
    crlf = b.count(b"\r\n")
    cr = b.count(b"\r") - crlf
    bad = [c for c in t if ord(c) < 0x20 and c not in "\n\t"]
    print("%-32s %6d B %4d lines md5=%s CRLF=%d bareCR=%d FFFD=%d ctrl=%d BOM=%s"
          % (p, len(b), t.count("\n"), hashlib.md5(b).hexdigest(), crlf, cr,
             t.count("\ufffd"), len(bad), b[:3] == b"\xef\xbb\xbf"))
