import io
from pathlib import Path

p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()

old = "    bool clamplast = false;                        // [v92] 最后一个 batch 的右端钳到 N"
assert s.count(old) == 1
s = s.replace(old, old + "\n    bool bclamp = false;                           // [v96] b >= bx 时夹到 bx-1", 1)

old = "        case 10: win = 1; rm = false; clamplast = true; break;  // [v92] 批窗, 末批右端 = N"
assert s.count(old) == 1
s = s.replace(old, old + "\n        case 11: win = 1; rm = false; clamplast = true; bclamp = true; break;  // [v96] v92 + 批号夹位", 1)

old = "            if (b < bx) { xb = lefty ? c.py[b] : c.px[b]; xe = openr ? c.N : (clamplast && b + 1 >= bx ? c.N : c.px[b + 1]); }"
assert s.count(old) == 1
NEW = ("            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;\n"
       "            if (bb >= 0 && bb < bx) { xb = lefty ? c.py[bb] : c.px[bb];"
       " xe = openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]); }")
s = s.replace(old, NEW, 1)

s = s.replace("'suffixcap': 9, 'clast': 10}", "'suffixcap': 9, 'clast': 10, 'bclamp': 11}", 1)
s = s.replace("'suffixcap', 'clast']", "'suffixcap', 'clast', 'bclamp']", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched", len(s))
