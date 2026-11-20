import io
from pathlib import Path
p = Path("tools/radius_hostsim.py")
s = io.open(p, encoding="utf-8").read()
old = "    bool bclamp = false;"
assert s.count(old) == 1
s = s.replace(old, old, 1)
new_flag = "    bool selfpair = false;                         // [v99] 只有 d2==0（点真的重合）才剔除"
s = s.replace("    bool znorm = false;", "", 1) if "znorm" in s else s
s = s.replace("    bool ljpx = false;                             // [v98] out[1] = j - px[b]（批内号，窗口仍是全量）",
              "    bool ljpx = false;                             // [v98] out[1] = j - px[b]（批内号，窗口仍是全量）\n" + new_flag, 1)
if new_flag not in s:
    anchor = "    bool ljpx = false;"
    assert s.count(anchor) == 1
    s = s.replace(anchor, anchor + "\n" + new_flag, 1)
old = "        case 12: win = 0; rm = false; lj = true; ljpx = true; break;  // [v98] 全量窗 + 批内号"
assert s.count(old) == 1
s = s.replace(old, old + "\n        case 13: win = 0; rm = c.ign; selfpair = true; break;  // [v99] 全量窗 + 仅重合点剔除", 1)
old = "                        if (rm && j == i) continue;"
assert s.count(old) == 1
s = s.replace(old, "                        if (rm && j == i && (!selfpair || d2 == 0.0f)) continue;", 1)
s = s.replace("'bclamp': 11, 'localj': 12}", "'bclamp': 11, 'localj': 12, 'selfpair': 13}", 1)
s = s.replace("'clast', 'bclamp', 'localj']", "'clast', 'bclamp', 'localj', 'selfpair']", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched", len(s), "selfpair" in s)
