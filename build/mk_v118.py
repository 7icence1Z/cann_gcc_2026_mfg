import io, os, shutil, re
from pathlib import Path

src, dst = Path("ops/radius/v84-suffixwin"), Path("ops/radius/v118-ringsweep")
if dst.exists(): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst / "op_kernel" / "radius.cpp"
t = io.open(k, encoding="utf-8").read()

def rep(old, new, cnt=1):
    global t
    c = t.count(old)
    assert c == cnt, (c, old[:60])
    t = t.replace(old, new, cnt)

# 1) 签名加 in/out cnt
rep("__gm__ int64_t *o0, __gm__ int64_t *o1) {",
    "__gm__ int64_t *o0, __gm__ int64_t *o1,\n                                        int64_t &cnt) {")
# 2) 去掉局部 cnt
rep("    const int64_t slot = i * k;\n    int64_t cnt = 0;", "    const int64_t slot = i * k;")
# 3) 二遍时 cnt 已满就直接跳过
rep("    if (r2 > 0.0f) {", "    if (r2 > 0.0f && cnt < k) {")
# 4) 尾部 -1 从函数里搬走
rep("""radius_done:
    // C6: 未命中槽位必须是 (-1, -1)
    for (int64_t c = cnt; c < k; ++c) {
        o0[slot + c] = -1;
        o1[slot + c] = -1;
    }
}""", """radius_done:
}""")
# 5) 调用点：两遍扫 + 统一填 -1
rep("        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);",
"""        int64_t cnt = 0;
        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1, cnt);
        // [v118] \u73af\u5f62\u626b\u63cf\uff1a\u4ece\u672c\u6279\u8d77\u70b9\u626b\u5230 n\uff0c\u672a\u6536\u6ee1 K \u518d\u56de\u5377\u5230 [0, xb)
        if (a.seg && cnt < a.k && xb > 0) {
            RadiusScanQuery<DD, FP16>(i, 0, xb, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1, cnt);
        }
        {
            const int64_t slot_ = i * a.k;
            for (int64_t c = cnt; c < a.k; ++c) {
                a.o0[slot_ + c] = -1;
                a.o1[slot_ + c] = -1;
            }
        }""")
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("v118 kernel bytes:", os.path.getsize(k))

# 6) hostsim policy 18
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
assert s.count("    bool rmlocal = false;") == 1
s = s.replace("    bool rmlocal = false;", "    bool rmlocal = false;\n    bool ring = false;                            // [v118] \u73af\u5f62\u626b\u63cf", 1)
old = "        case 17: win = 1; rm = false; openr = true; lj = true; break;"
assert s.count(old) == 1
i = s.index(old); j2 = s.index("\n", i)
s = s[:j2] + "\n        case 18: win = 1; rm = false; openr = true; ring = true; break;  // [v118] \u73af\u5f62" + s[j2:]
old = "                for (int64_t j = xb; j < xe; ++j) {"
assert s.count(old) == 1
s = s.replace(old, """                const int64_t jn = ring ? xe : (xe - xb);
                for (int64_t t = 0; t < jn; ++t) {
                    const int64_t j = ring ? ((xb + t < xe) ? (xb + t) : (xb + t - xe)) : (xb + t);""", 1)
i = s.index("choices=['spec'"); j2 = s.index("]", i)
s = s[:j2] + ", 'ring'" + s[j2:]
m = re.search(r"pol_val\s*=\s*\{([^}]*)\}", s)
s = s[:m.end()-1] + ", 'ring': 18" + s[m.end()-1:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim patched:", len(s), "B")
