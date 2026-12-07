# -*- coding: utf-8 -*-
"""Structure scan for comment stripping safety."""
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
t = p.read_text(encoding="utf-8")
L = t.split("\n")
print("bytes", len(t.encode()), "lines", len(L))
print("raw-string markers R\"( :", t.count('R"('))
print("block comment open /*:", t.count("/*"), " close */:", t.count("*/"))
full = [l for l in L if l.lstrip().startswith("//")]
print("full-line // count", len(full))
print("bytes in those lines", sum(len(l.encode()) + 1 for l in L if l.lstrip().startswith("//")))
cont = [i + 1 for i, l in enumerate(L) if l.rstrip().endswith("\\")]
print("lines ending with backslash:", len(cont), cont[:20])
for i, l in enumerate(L):
    if "/*" in l or "*/" in l:
        print("BLK", i + 1, l[:140])
