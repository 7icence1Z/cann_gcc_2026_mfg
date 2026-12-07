# -*- coding: utf-8 -*-
"""Byte-level self-check for the two qt4i deliverables (no charset traps)."""
import io, hashlib, os, sys

ROOT = r"D:\cann_gcc_2026_mfg"
FILES = [
    r"ops\radius\v1370-us4qt\NOTES.md",
    r"ops\radius\v1370-us4qt\op_kernel\radius.cpp",
    r"build\cb01\qt4i\NOTES.md",
]

out = []
for rel in FILES:
    p = os.path.join(ROOT, rel)
    b = io.open(p, "rb").read()
    t = b.decode("utf-8")
    ctrl = [hex(ord(c)) for c in t if ord(c) < 0x20 and c not in "\n\t"]
    out.append("%-42s %7d B  LF=%-4d CRLF=%-3d CR=%-3d ctrl=%-5s md5=%s"
               % (rel, len(b), t.count("\n"), t.count("\r\n"), t.count("\r"),
                  ctrl if ctrl else "clean", hashlib.md5(b).hexdigest().upper()))

pk = io.open(os.path.join(ROOT, FILES[0]), encoding="utf-8").read()
out.append("")
out.append("has 现价化 section      : %s" % ("## 现价化（2026-11-26 11:1x" in pk))
out.append("frozen 4 still intact   : %s" % ("冻结文本，不改一字" in pk))
out.append("tiered criteria present : %s" % ("分档预登记" in pk))
out.append("enumeration verdict     : %s" % ("排序理由已被 `v1460-gmask` 的判题负结果作废" in pk))

io.open(os.path.join(ROOT, r"build\cb01\qt4i\_out\vfy.txt"), "w",
        encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
print("\n".join(out))
