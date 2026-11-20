import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v184-orphanempty"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
"""
assert s.count(old) == 1, "blk %d" % s.count(old)
new = """        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        // [v184] \u5b64\u513f\u8f74\uff1ay \u7b2c b \u6279\u82e5\u6ca1\u6709\u5bf9\u5e94\u7684 x \u6279\uff08b >= bx\uff09\uff0c
        //   \u9898\u9762 L310\u300c\u7981\u6b62\u8de8 batch \u914d\u5bf9\u300d=> \u8be5\u67e5\u8be2\u6574\u6bb5 (-1,-1)\u3002
        //   \u8fd9\u4e00\u884c\u4e0d\u53d7 a.seg \u95e8\u63a7\uff1ab < bx \u65f6\u4e0e v115 \u9010\u4f4d\u76f8\u540c\uff08\u7528\u4f8b 1 \u5fc5 Pass\uff09\u3002
        if (b >= a.bx) { xe = 0; }
"""
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v184 \u5df2\u5efa\uff1ab >= bx => xe = 0")
