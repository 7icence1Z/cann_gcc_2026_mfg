import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v182-pyslice"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = """        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] \u540e\u7f00\u7a97\uff1a\u4ece\u672c batch \u8d77\u70b9\u626b\u5230\u6570\u7ec4\u672b\u5c3e
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
assert s.count(old) == 1, ("old 块匹配 %d 次" % s.count(old))
new = """        if (a.seg) {
            // [v182] \u5047\u8bbe\u91d1\u6807\u7528 ptr_y \u5207 x\uff08\u9898\u9762 L267/L268: \u4e24\u4e2a ptr \u5404\u81ea\u72ec\u7acb\uff09
            if (b < a.by) {
                xb = a.py[b];
                xe = (a.py[b + 1] < a.n) ? a.py[b + 1] : a.n;
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v182: \u7a97\u5df2\u6539\u4e3a [py[b], min(py[b+1], n))")
