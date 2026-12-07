import io
import re
import sys

p = r"ops\radius\v2366-c3cut\NOTES.md"
t = io.open(p, encoding="utf-8", newline="").read()
print("LEN", len(t))
print("CRLF", t.count("\r\n"), "BOM", t.startswith("\ufeff"), "FFFD", t.count("\ufffd"))
lines = t.split("\n")
pat = re.compile(r"RESULT|GATE\d|outsum|预登记|sid\s*[:：]|全绿|FAIL|PASS|唯一变量|血统")
for i, l in enumerate(lines):
    if pat.search(l):
        print("%4d  %s" % (i + 1, l[:190]))
