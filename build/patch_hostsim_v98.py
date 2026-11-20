import io
from pathlib import Path

p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()

# 1) 新开关
old = "    bool bclamp = false;                           // [v96] b >= bx 时夹到 bx-1"
assert s.count(old) == 1
s = s.replace(old, old + "\n    bool ljpx = false;                             // [v98] out[1] = j - px[b]（批内号，窗口仍是全量）", 1)

# 2) 新策略 12
old = "        case 11: win = 1; rm = false; clamplast = true; bclamp = true; break;  // [v96] v92 + 批号夹位"
assert s.count(old) == 1
s = s.replace(old, old + "\n        case 12: win = 0; rm = false; lj = true; ljpx = true; break;  // [v98] 全量窗 + 批内号", 1)

# 3) 写 out[1] 的位置：lj 时减去偏移（ljpx 用 px[b]，否则用 xb）
old = "                    out[E + i * c.K + cnt] = lj ? (j - xb) : j;"
print("write sites:", s.count(old))
assert s.count(old) >= 1
NEW = ("                    out[E + i * c.K + cnt] = lj ? (j - (ljpx ? ((bx > 1 && b >= 0 && b < bx) ? c.px[b] : 0) : xb)) : j;")
s = s.replace(old, NEW)

s = s.replace("'suffixcap': 9, 'clast': 10, 'bclamp': 11}", "'suffixcap': 9, 'clast': 10, 'bclamp': 11, 'localj': 12}", 1)
s = s.replace("'suffixcap', 'clast', 'bclamp']", "'suffixcap', 'clast', 'bclamp', 'localj']", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok", len(s))
