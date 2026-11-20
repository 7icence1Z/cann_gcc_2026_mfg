# -*- coding: utf-8 -*-
import io, re, os
from fractions import Fraction as F

rows = io.open("build/shotlog.tsv", encoding="utf-8").read().splitlines()
hdr = rows[0].split("\t")
print("HEADER:", hdr)
prec = []
for r in rows[1:]:
    c = r.split("\t")
    d = dict(zip(hdr, c))
    print("\t".join(c[:6]))
