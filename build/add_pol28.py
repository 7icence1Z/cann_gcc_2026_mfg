import io
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
a1 = "    bool pxwin = false;                            // [v111] \u7a97\u53e3\u6309\u67e5\u8be2\u81ea\u5df1\u7684 x \u6279\u6b21 [px[bp],px[bp+1])\uff0c\u5254\u9664\u5168\u5c40 j==i"
assert s.count(a1) == 1
s = s.replace(a1, a1 + "\n    bool pyslice = false;   // [v148] x \u6309 ptr_y \u5207\u7247\uff08\u672b\u6279\u4e0d\u622a\u53f3\u7aef\uff09", 1)
a2 = "        case 21: win = c.ign ? 1 : 0; rm = c.ign; break;"
assert s.count(a2) == 1
s = s.replace(a2, "        case 28: win = 1; rm = c.ign; pyslice = true; break;   // [v148] x[py[b]:py[b+1]]\uff0c\u672b\u6279\u5230 N\n" + a2, 1)
a3 = """        if (win == 1) {
            if (fullfb && bx > 0 && b >= bx) {"""
assert s.count(a3) == 1
s = s.replace(a3, """        if (win == 1) {
            if (pyslice) {                              // [v148] x \u6309 ptr_y \u5207\uff0c\u672b\u6279\u4e0d\u622a\u53f3\u7aef
                if ((b + 1) < by) { xb = c.py[b]; xe = c.py[b + 1]; }
                else { xb = 0; xe = c.N; }
            } else if (fullfb && bx > 0 && b >= bx) {""", 1)
a4 = "'closedlocalfull': 24"
assert s.count(a4) == 1
s = s.replace(a4, "'closedlocalfull': 24, 'pyslice': 28", 1)
a5 = "'closedlocalfull'"
i = s.index("choices=[")
j = s.index("]", i)
s = s[:i] + "choices=['spec', 'full', 'v25', 'v22', 'v12', 'bjlocal', 'suffix', 'pxquery', 'pywin', 'suffixcap', 'clast', 'bclamp', 'localj', 'selfpair', 'pxwin', 'suffixskip', 'suffixlocal', 'localgate', 'closedg', 'capfill', 'suffixlj', 'ring', 'yframe', 'closedlocal', 'closedlocalfull', 'closedlocalclamp', 'prefixg', 'prefixnone', 'pyslice'" + s[j:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched, bytes:", len(s))
