import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v183-fullwinlocal"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()

# 1) 签名：加 xex（剔除基准的 x 起点，与扫描起点解耦）
old_sig = "void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t yb,"
assert s.count(old_sig) == 1, "sig %d" % s.count(old_sig)
s = s.replace(old_sig, "void RadiusScanQuery(int64_t i, int64_t xb, int64_t xe, int64_t xex, int64_t yb,")

# 2) 4 路展开的剔除基准 xb -> xex
for u in ("+ 0", "+ 1", "+ 2", "+ 3"):
    o = "((j %s) - xb) == (i - yb)" % u
    assert s.count(o) == 1, (u, s.count(o))
    s = s.replace(o, "((j %s) - xex) == (i - yb)" % u)
# 3) 尾路
o = "(j - xb) == (i - yb)"
assert s.count(o) == 1, "tail %d" % s.count(o)
s = s.replace(o, "(j - xex) == (i - yb)")

# 4) 调用点
o = "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x"
assert s.count(o) == 1, "call %d" % s.count(o)
s = s.replace(o, "RadiusScanQuery<DD, FP16>(i, xb, xe, xex, yb, a.x")

# 5) 窗：恒全局 [0, n)；剔除基准独立算
old_blk = """        const int64_t yb = a.seg ? a.py[b] : 0;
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
assert s.count(old_blk) == 1, "blk %d" % s.count(old_blk)
new_blk = """        // [v183] \u7528\u4f8b 1 \u786c\u8bc1\uff1agolden \u5bf9\u6bcf\u4e2a\u67e5\u8be2\u90fd\u4ece x[0] \u5f00\u59cb\u626b\uff08\u8d77\u70b9\u6052 0\uff09
        //   \u53e6\uff1a\u7528\u4f8b 2 \u4e0a\u300c\u6279\u5185\u53f7\u5254\u9664\u300d\u8bfb\u6570\u4f18\u4e8e\u300c\u5168\u5c40\u53f7\u5254\u9664\u300d
        //   => \u626b\u63cf\u7a97\u4e0e\u5254\u9664\u57fa\u51c6\u89e3\u8026\uff1a\u7a97 = [0, n)\uff0c\u5254\u9664\u57fa\u51c6\u4ecd\u7528\u6279\u5185\u53f7
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xex = 0;
        if (a.seg) {
            if (b < a.bx) { xex = a.px[b]; }
        }
        int64_t xb = 0;
        int64_t xe = a.n;"""
s = s.replace(old_blk, new_blk)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v183 \u5df2\u5efa\uff1a\u7a97 [0,n) + \u6279\u5185\u53f7\u5254\u9664\u57fa\u51c6")
