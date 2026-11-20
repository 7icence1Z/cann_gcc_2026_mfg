import io, hashlib
R = "tools/radius_hostsim.py"
s = io.open(R, encoding="utf-8").read()
print("md5 before:", hashlib.md5(s.encode("utf-8")).hexdigest().upper())

# 1) flag
a1 = "    bool bclampfb = false; // [v138] \u95ed\u5408\u7a97\u4f46 b>=bx \u65f6\u5939\u5230\u672b\u6279"
assert s.count(a1) == 1, s.count(a1)
s = s.replace(a1, a1 + "\n    bool prefixf = false;   // [v145] \u524d\u7f00\u7a97 [0, px[b+1])\uff08\u5f02\u5e38\u5199\u6cd5 x[:ptr_x[b+1]]\uff09", 1)

# 2) policies
a2 = "    case 15: win = 1; rm = c.ign; openr = true; break;   // [v114] [px[b], N) + \u5168\u5c40 j==i \u5254\u9664"
assert s.count(a2) == 1, s.count(a2)
s = s.replace(a2, a2 + "\n    case 26: win = 1; rm = c.ign; prefixf = true; break;  // [v145] \u524d\u7f00\u7a97 [0, px[b+1]) + \u5168\u5c40 j==i"
                       + "\n    case 27: win = 1; rm = false; prefixf = true; break;   // [v146] \u524d\u7f00\u7a97 + \u4e0d\u5254\u9664", 1)

# 3) window
a3 = """                xb = lefty ? c.py[bb] : c.px[bb];
                xe = openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]);"""
assert s.count(a3) == 1, s.count(a3)
s = s.replace(a3, """                xb = prefixf ? 0 : (lefty ? c.py[bb] : c.px[bb]);
                xe = prefixf ? ((bb + 1 <= bx) ? c.px[bb + 1] : c.N)
                             : (openr ? c.N : (clamplast && bb + 1 >= bx ? c.N : c.px[bb + 1]));""", 1)

# 4) dict
a4 = "'suffix': 6,"
assert s.count(a4) == 1, s.count(a4)
i = s.index("pol_val = {")
j = s.index("}", i)
seg = s[i:j]
print("dict head:", seg[:150])
s = s[:j] + ", 'prefixg': 26, 'prefixnone': 27" + s[j:]

io.open(R, "w", encoding="utf-8", newline="\n").write(s)
print("md5 after :", hashlib.md5(s.encode("utf-8")).hexdigest().upper())
print("bytes:", len(s))
