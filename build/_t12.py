# -*- coding: utf-8 -*-
import io
P = r"build\VERDICTS_1204.md"
t = io.open(P, encoding="utf-8", newline="").read()
L = t.split("\n")
for i in range(len(L)-8, len(L)):
    print(i+1, repr(L[i]))
