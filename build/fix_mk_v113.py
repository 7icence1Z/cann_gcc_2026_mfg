import io
s = io.open("build/mk_v113.py", encoding="utf-8").read()
# 换掉第 3 步：RadiusFillRange 在 v112 血统里不存在，得从 v110 抽；分派点改到查询循环之前
old_start = s.index("# ---- 3)")
new_tail = '''# ---- 3) \u4ece v110 \u62bd RadiusFillRange\uff08v112 \u8840\u7edf\u91cc\u6ca1\u6709\u8fd9\u4e2a\u51fd\u6570\uff09----
vv = io.open("ops/radius/v110-vec/op_kernel/radius.cpp", encoding="utf-8").read()
fi = vv.find("inline void RadiusFillRange")
assert fi != -1
head = vv.rfind("\\n//", 0, fi)          # \u8fde\u540c\u4e0a\u9762\u7684\u6ce8\u91ca\u4e00\u8d77\u62bd
assert head != -1
seg = vv[head:fi]
depth = 0
k2 = vv.index("{", fi)
end = None
for idx in range(k2, len(vv)):
    if vv[idx] == "{": depth += 1
    elif vv[idx] == "}":
        depth -= 1
        if depth == 0: end = idx + 1; break
assert end is not None
fill_fn = vv[head:end]
assert "RadiusFillRange" in fill_fn and fill_fn.count("{") >= 2, fill_fn[:200]
print("抽到 RadiusFillRange bytes:", len(fill_fn))

# ---- 4) \u63d2\u5165\u5411\u91cf\u5757 + fill \u51fd\u6570 + \u5206\u6d3e ----
anchor = M1
assert t.count(anchor) == 1
t = t.replace(anchor, block + "\\n" + fill_fn + "\\n\\n" + anchor, 1)

old = """    for (int64_t i = a.q0; i < a.q1; ++i) {
        // \u6279\u8fb9\u754c\u53ea\u524d\u8fdb\uff1ai \u5355\u8c03 \u21d2 b \u5355\u8c03"""
assert t.count(old) == 1, t.count(old)
new = """    // [v113] Tier A \u5206\u6d3e\uff1afp32 \u4e14 n \u80fd\u6574\u5217\u9a7b\u7559 UB \u624d\u8d70\u5411\u91cf\u8def\u5f84\uff0c\u5176\u4f59\u8d70 v112 \u6807\u91cf\u515c\u5e95\u3002
    //   \u5411\u91cf\u8def\u5f84\u53ea\u5199\u547d\u4e2d\u69fd \u21d2 \u5148\u628a\u672c\u6838\u533a\u95f4\u5237\u6ee1 (-1,-1)\uff08\u4e0e\u6807\u91cf\u8def\u5f84\u6bcf\u67e5\u8be2\u5c3e\u90e8\u5237\u7684\u7ed3\u679c\u4e00\u81f4\uff09
    if (!FP16 && a.n >= 256 && a.n <= VEC_NMAX) {
        RadiusFillRange(a.o0, a.q0 * a.k, a.q1 * a.k);
        RadiusFillRange(a.o1, a.q0 * a.k, a.q1 * a.k);
        RadiusVecRun<DD>(a);
        return;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
        // \u6279\u8fb9\u754c\u53ea\u524d\u8fdb\uff1ai \u5355\u8c03 \u21d2 b \u5355\u8c03"""
t = t.replace(old, new, 1)

io.open(k, "w", encoding="utf-8", newline="\\n").write(t)
print("v113 kernel bytes:", os.path.getsize(k))
'''
s = s[:old_start] + new_tail
io.open("build/mk_v113.py", "w", encoding="utf-8", newline="\n").write(s)
print("mk_v113.py rewritten")
