# -*- coding: utf-8 -*-
import pathlib

p = pathlib.Path(__file__).with_name("stage572.py")
t = p.read_text(encoding="utf-8")
a = '    "p572f": HERE / "pkg572f",'
b = '    "p572f": HERE / "pkg572f",\n    "p572g": HERE / "pkg572g",'
assert t.count(a) == 1
t = t.replace(a, b)
c = 'FILES = {"p572": PKG_FILES, "p572f": PKG_FILES, "p550": PKG_FILES}'
d = 'FILES = {"p572": PKG_FILES, "p572f": PKG_FILES, "p572g": PKG_FILES, "p550": PKG_FILES}'
assert t.count(c) == 1
t = t.replace(c, d)
p.write_text(t, encoding="utf-8", newline="\n")
print([l.strip() for l in t.splitlines() if "p572g" in l])
