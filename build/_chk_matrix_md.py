# -*- coding: utf-8 -*-
t = open("build/cellrank/MATRIX_1118.md", encoding="utf-8").read()
ls = t.splitlines()
rows = [l for l in ls if l.startswith("| ") and l.count("|") == 5 and "`" in l]
print("lines", len(ls), "| 9/9 by>1 present:", "9/9 条 by>1" in t)
print("table rows:", len(rows))
print("first:", rows[0])
print("last :", rows[-1])
