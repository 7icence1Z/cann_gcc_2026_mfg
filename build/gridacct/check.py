# -*- coding: utf-8 -*-
"""REPORT.md 交付体检：换行/控制字符/替换符/字节/行数/md5。只读。"""
import hashlib
p = r"D:\cann_gcc_2026_mfg\build\gridacct\REPORT.md"
b = open(p, "rb").read()
t = b.decode("utf-8")
crlf = b.count(b"\r\n")
bare_cr = b.count(b"\r") - crlf
ctrl = [(i, c) for i, c in enumerate(t) if ord(c) < 0x20 and c not in "\n\t"]
bad = [i for i, c in enumerate(t) if c == "\ufffd"]
lines = t.count("\n") + (0 if t.endswith("\n") else 1)
print("bytes      =", len(b))
print("lines      =", lines)
print("trailing_nl=", t.endswith("\n"))
print("md5        =", hashlib.md5(b).hexdigest().upper())
print("CRLF       =", crlf, "(must be 0)")
print("bare CR    =", bare_cr, "(must be 0)")
print("ctrl chars =", len(ctrl), "(must be 0)")
print("U+FFFD     =", len(bad), "(must be 0)")
tab = t.count("\t")
print("tabs       =", tab)
ok = (crlf == 0 and bare_cr == 0 and len(ctrl) == 0 and len(bad) == 0)
print("RESULT:", "CLEAN" if ok else "DIRTY")
