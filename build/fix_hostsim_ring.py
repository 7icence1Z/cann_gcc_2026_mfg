import io, re
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
if "case 18:" not in s:
    assert s.count("    bool rmlocal = false;") == 1
    s = s.replace("    bool rmlocal = false;", "    bool rmlocal = false;\n    bool ring = false;                            // [v118] \u73af\u5f62\u626b\u63cf", 1)
    old = "        case 17: win = 1; rm = false; openr = true; lj = true; break;"
    assert s.count(old) == 1
    i = s.index(old); j2 = s.index("\n", i)
    s = s[:j2] + "\n        case 18: win = 1; rm = false; openr = true; ring = true; break;  // [v118] \u73af\u5f62" + s[j2:]
    i = s.index("choices=['spec'"); j2 = s.index("]", i)
    s = s[:j2] + ", 'ring'" + s[j2:]
    m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
    s = s[:m.end()-1] + ", 'ring': 18" + s[m.end()-1:]
# 按行号精确改内层循环（16 空格那条）
lines = s.splitlines(True)
idx = [n for n, l in enumerate(lines) if l == "                for (int64_t j = xb; j < xe; ++j) {\n"]
assert len(idx) == 1, idx
n = idx[0]
lines[n:n+1] = ["                const int64_t jn = ring ? xe : (xe - xb);\n",
                "                for (int64_t t = 0; t < jn; ++t) {\n",
                "                    const int64_t j = ring ? ((xb + t < xe) ? (xb + t) : (xb + t - xe)) : (xb + t);\n"]
io.open(p, "w", encoding="utf-8", newline="\n").write("".join(lines))
print("hostsim patched:", sum(len(x) for x in lines), "B；ring 出现次数:", "".join(lines).count("ring"))
