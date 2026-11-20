import io

# ---------- A) hostsim policy 7: 查询区间 [0, min(px[b+1], M))，i >= N 的查询留空 ----------
p = "tools/radius_hostsim.py"
s = io.open(p, encoding="utf-8").read()
old = "            const int64_t yb = c.px[b], ye = c.px[b + 1];\n            const int64_t xb = c.px[b], xe = c.N;"
assert s.count(old) == 1
s = s.replace(old, "            const int64_t yb = c.px[b], ye = (c.px[b + 1] < c.M) ? c.px[b + 1] : c.M;   // 越界钳到 M\n            const int64_t xb = c.px[b], xe = c.N;", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("hostsim ok")

# ---------- B) kernel: seg 模式下 i >= n 的查询留空 ----------
k = "ops/radius/v85-pxquery/op_kernel/radius.cpp"
t = io.open(k, encoding="utf-8").read()
old = """        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
assert t.count(old) == 1
new = """        if (a.seg) {
            // [v85] golden 的查询区间也由 ptr_x 决定 ⇒ 只处理 i < n，其余整段留 (-1,-1)
            if (b < a.bx && i < a.n) {
                xb = a.px[b];
                xe = a.n;          // [v84] 后缀窗：从本 batch 起点扫到数组末尾
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
t = t.replace(old, new, 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(t)
print("kernel ok", len(t.encode("utf-8")), "B")
