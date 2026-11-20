import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
orig = s

anchor = "    bool pxwin = false;"
assert s.count(anchor) == 1
s = s.replace(anchor, """    bool fullfb = false;   // [v137] \u95ed\u5408\u7a97\u4f46 b>=bx \u65f6\u56de\u9000\u5230\u5168\u91cf\u7a97
    bool bclampfb = false; // [v138] \u95ed\u5408\u7a97\u4f46 b>=bx \u65f6\u5939\u5230\u672b\u6279
""" + anchor, 1)

l159 = "    case 23: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; break;  // [v134] \u95ed\u5408\u6279\u7a97 + \u6279\u5185\u53f7\u5254\u9664"
assert s.count(l159) == 1
s = s.replace(l159, l159 + """
    case 24: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; fullfb = true; break;    // [v137] \u8d8a\u754c\u6279 -> \u5168\u91cf
    case 25: win = c.ign ? 1 : 0; rm = c.ign; rmlocal = true; bclampfb = true; break;  // [v138] \u8d8a\u754c\u6279 -> \u672b\u6279""", 1)

a3 = """        if (win == 1) {
            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;"""
assert s.count(a3) == 1
s = s.replace(a3, """        if (win == 1) {
            if (fullfb && bx > 0 && b >= bx) {          // [v137] \u8d8a\u754c\u6279\uff1a\u56de\u9000\u5230\u5168\u91cf\u7a97
                xb = 0; xe = c.N;
            } else if (bclampfb && bx > 0 && b >= bx) { // [v138] \u8d8a\u754c\u6279\uff1a\u5939\u5230\u672b\u6279
                xb = c.px[bx - 1]; xe = c.N;
            } else {
            int64_t bb = (bclamp && b >= bx) ? (bx - 1) : b;""", 1)

a4 = """            } else {
                xb = 0;
                xe = 0;
            }
        }
        for (int64_t i = yb; i < ye; ++i) {"""
assert s.count(a4) == 1
s = s.replace(a4, """            } else {
                xb = 0;
                xe = 0;
            }
            }
        }
        for (int64_t i = yb; i < ye; ++i) {""", 1)

n1 = s.count("'yframe', 'closedlocal']")
assert n1 == 1
s = s.replace("'yframe', 'closedlocal']", "'yframe', 'closedlocal', 'closedlocalfull', 'closedlocalclamp']", 1)
n2 = s.count("'closedlocal': 23}")
assert n2 == 1
s = s.replace("'closedlocal': 23}", "'closedlocal': 23, 'closedlocalfull': 24, 'closedlocalclamp': 25}", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched", len(orig), "->", len(s))
