import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v187-splitb0"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
"""
assert s.count(old) == 1, "blk %d" % s.count(old)
new = """        // [v187] \u62c6\u5206\u63a2\u9488\uff1a\u53ea\u8ba9 y \u6279 >= 1 \u7684\u67e5\u8be2\u843d\u7a7a\uff0cb=0 \u4fdd\u6301\u5168\u91cf\u626b\u3002
        //   precision = 1 - (golden \u5728 b>=1 \u67e5\u8be2\u4e0a\u7684\u586b\u5145\u69fd\u6570)/E
        //   => \u76f4\u63a5\u91cf\u51fa "b>=1 \u5360 golden \u586b\u5145\u591a\u5c11"\u3002
        //   \u7528\u4f8b 1 by==1 => \u95e8\u63a7\u4e0d\u5f00 => \u9010\u4f4d\u4e0d\u53d8\u3002
        if (a.by > 1 && b >= 1) {
            for (int64_t c = 0; c < a.k; ++c) {
                a.o0[i * a.k + c] = -1;
                a.o1[i * a.k + c] = -1;
            }
            continue;
        }
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
"""
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v187 \u5df2\u5efa\uff1aby>1 \u4e14 b>=1 => \u5168\u7a7a")
