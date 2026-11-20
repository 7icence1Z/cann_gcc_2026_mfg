import io
from pathlib import Path

p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()

old = ("            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;\n"
       "            if (bb >= 0 && bb < bx) { xb = lefty ? c.py[bb] : c.px[bb];"
       " xe = openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]); }")
assert s.count(old) == 1
NEW = ("            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;\n"
       "            if (bb >= 0 && bb < bx) {\n"
       "                xb = lefty ? c.py[bb] : c.px[bb];\n"
       "                xe = openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]);\n"
       "            } else {\n"
       "                xb = 0;\n"
       "                xe = 0;\n"
       "            }")
s = s.replace(old, NEW, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok", len(s))
