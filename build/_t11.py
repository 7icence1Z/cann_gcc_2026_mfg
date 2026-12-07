# -*- coding: utf-8 -*-
import io, hashlib
P = r"build\VERDICTS_1204.md"
raw = io.open(P, "rb").read()
t = raw.decode("utf-8")
print("before: %d B / %d lines / CRLF %d" % (len(raw), t.count("\n")+1, t.count("\r\n")))
print("--- tail 12 lines ---")
for l in t.rstrip("\n").split("\n")[-12:]:
    print("|", l[:170])
