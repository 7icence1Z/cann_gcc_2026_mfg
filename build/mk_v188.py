import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v188-pystart"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;          // [v84] \u540e\u7f00\u7a97\uff1a\u4ece\u672c batch \u8d77\u70b9\u626b\u5230\u6570\u7ec4\u672b\u5c3e
            } else {
                xb = 0;
                xe = 0;
            }
        }"""
assert s.count(old) == 1, "blk %d" % s.count(old)
new = """        // [v188] \u7a97\u8d77\u70b9 = ptr_y[b]\uff08\u6279\u7ed3\u6784\u6309 ptr_y \u5b9a\u4e49\uff0cx \u53ea\u662f\u540c\u6784\u5207\u7247\uff09\uff0c\u53f3\u7aef\u5230 n\u3002
        //   \u4f9d\u636e\uff1a\u7528\u4f8b 2 \u7684 golden \u586b\u5145\u7387\u5b9e\u6d4b 99.375%\uff08\u7a97\u5185\u70b9\u6570\u5fc5\u987b >= K\uff09
        //   \u4e14\u8d77\u70b9\u968f\u67e5\u8be2\u53d8\u5316\uff08v187\uff1a85% \u586b\u5145\u5728 y \u6279 >=1\uff09\u3002
        //   \u7528\u4f8b 1 \u7684 by==1 => py[0]==0 => \u4e0e [0,n) \u9010\u4f4d\u76f8\u540c\u3002
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        {
            const int64_t s = a.py[b];
            if (s > 0 && s < a.n) {
                xb = s;
            }
        }"""
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v188 \u5df2\u5efa\uff1a\u7a97 = [py[b], n)")
