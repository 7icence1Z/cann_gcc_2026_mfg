# -*- coding: utf-8 -*-
import pathlib
d = pathlib.Path(r"build/v2118_verify")
s = (d / "_run_v2118_child.py").read_text(encoding="utf-8")
s = s.replace("PKG = 'v2118-c3c5-fp16-fast'", "PKG = 'v2116-t29-combo'")
s = s.replace("build\\v2118_verify'", "build\\v2118_verify\\_out_parent'")
(d / "_parent_child.py").write_text(s, encoding="utf-8", newline="\n")
print("ok", s.count("v2116-t29-combo"), s.count("_out_parent"))
