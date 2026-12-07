# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\nhxprobe.py"
b = io.open(P, "rb").read()
t = b.decode("utf-8")
bad = [(i, c, ord(c)) for i, c in enumerate(t) if ord(c) < 32 and c not in "\n\t"]
print("控制字符 %d 个：" % len(bad))
for i, c, o in bad:
    print("  offset %d  U+%04X  ctx=%r" % (i, o, t[max(0, i - 45):i + 20]))
print("CRLF=%d  BOM=%s" % (t.count("\r\n"), t.startswith(u"\ufeff")))
t2 = t.replace("\r\n", "\n")
for i, c, o in bad:
    t2 = t2.replace(c, " ")
t2 = "\n".join(ln.rstrip() for ln in t2.split("\n"))
io.open(P, "w", encoding="utf-8", newline="\n").write(t2)
b2 = io.open(P, "rb").read()
t3 = b2.decode("utf-8")
assert b2.count(b"\r") == 0
print("after: bytes=%d lines=%d ctrl=%d CRLF=0 md5=%s"
      % (len(b2), t3.count("\n"),
         sum(1 for c in t3 if ord(c) < 32 and c not in "\n\t"),
         hashlib.md5(b2).hexdigest()))
