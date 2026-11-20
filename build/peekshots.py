import io, re
s = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
lines = s.splitlines()
for i, l in enumerate(lines):
    if re.search(r"v(111|114|116|118|120|128|117b|115|133|135|125|142|148|150|151|134)\b", l) and re.search(r"0\.[0-9]{2,}", l):
        print("%4d  %s" % (i+1, l[:170]))
