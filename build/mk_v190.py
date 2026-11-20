import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v190-pynorm"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
"""
assert s.count(old) == 1, "blk %d" % s.count(old)
new = """        // [v190] \u5f52\u4e00\u5316\u7684 ptr_y \u4f5c\u4e3a x \u7a97\u8d77\u70b9\uff1astart = py[b] - py[0]\u3002
        //   v188 \u5b9e\u6d4b\u5f97 py[0] > 0\uff08\u7528\u4f8b 1 \u4ece 4800 \u6389\u5230 4597\uff09\u800c px[0] == 0\u3002
        //   b==0 \u65f6 start \u6052\u4e3a 0 => \u7528\u4f8b 1 \u9010\u4f4d\u4e0d\u53d8\u3002
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        {
            const int64_t s = a.py[b] - a.py[0];
            if (s > 0 && s < a.n) {
                xb = s;
            }
        }
"""
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v190 \u5df2\u5efa\uff1astart = py[b] - py[0]")
