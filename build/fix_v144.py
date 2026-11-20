import io
p = "ops/radius/v144-padprobe/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
# 1) struct field
a1 = "    bool ignSame;"
if s.count(a1) != 1:
    import re
    m = [l for l in s.splitlines() if "bool" in l and ";" in l]
    print("bool fields:", m[:8]); raise SystemExit("anchor1")
s = s.replace(a1, "    bool ignSame;\n    bool probePad;   // [v144] \u8bca\u65ad\u63a2\u9488\uff1aby>1 \u65f6\u4f59\u69fd\u586b (i,-2)", 1)
# 2) SetTiling
a2 = "        args_.ignSame = (td.ignoreSame != 0u);"
assert s.count(a2) >= 1, s.count(a2)
i = s.rindex(a2)
j = s.index("\n", i)
s = s[:j] + "\n        args_.probePad = (td.by > 1u);   // [v144] case1\uff08by==1\uff09\u8d70\u771f\u5b9e\u8def\u5f84\uff0c\u4e0d\u6270" + s[j:]
# 3) fill loop
a3 = """    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = i;
        o1[slot + c] = -2;
    }"""
assert s.count(a3) == 1, s.count(a3)
s = s.replace(a3, """    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = a.probePad ? i : -1;
        o1[slot + c] = a.probePad ? -2 : -1;
    }""", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")
