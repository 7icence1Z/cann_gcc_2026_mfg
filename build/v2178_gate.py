import io
SRC = "ops/radius/v2173-c6-bisect/op_kernel/radius.cpp"
DST = "ops/radius/v2178-c6-bisect-s2/op_kernel/radius.cpp"
raw = io.open(SRC, "rb").read()
assert b"\r" not in raw
lines = raw.split(b"\n")
assert lines[-1] == b""
i = 4401 - 1
assert lines[i].strip().startswith(b"syncAll();") and b"#2" in lines[i], lines[i]
assert b"#2b" not in lines[i]
BLK = u"""    // ================= [v2178-c6-bisect-s2 \u00b7 \u552f\u4e00\u53d8\u91cf] \u9636\u6bb5 1-2 / \u9636\u6bb5 3-4 \u4e8c\u5206\u95f8 =================
    //   \u8840\u7edf\u4e32\uff1av2175(s6\uff0cT56 \u4ecd RE) \u2192 v2176(s4\uff0cT57 \u4ecd RE) \u21d2 507015 \u5728\u9636\u6bb5 1-4\uff08`sync#3` \u4e4b\u524d\uff09\u3002
    //   \u672c\u5305\u628a\u95f8\u653e\u5728\u9636\u6bb5 2 \u7684 `sync#2`\uff08L4401\uff0c\u70b9/\u67e5\u8be2\u4e24\u5f20\u76f4\u65b9\u56fe\u90fd\u521a\u5199\u5b8c\uff09\u4e4b\u540e\uff1a
    //   `kW` \u6863\u6574\u6bb5\u4e0d\u6267\u884c\u9636\u6bb5 3\uff08\u76f4\u65b9\u56fe\u5f52\u7ea6/\u524d\u7f00/\u683c\u8868\uff09\u4e0e\u9636\u6bb5 4\uff08\u88c5\u6c60 scatter \u8fdb o0/o1 \u5e73\u9762\uff09\u3002
    //   \u9884\u767b\u8bb0\uff1ac6 \u4ecd RE \u21d2 \u5728\u9636\u6bb5 1-2\uff1bc6 \u53d8 WA/Pass \u21d2 \u5728\u9636\u6bb5 3-4\u3002
    if (kW) { return true; }"""
blk = BLK.encode("utf-8").split(b"\n")
out = lines[:i+1] + blk + lines[i+1:]
data = b"\n".join(out)
assert b"\r" not in data and data.endswith(b"\n")
io.open(DST, "wb").write(data)
print("bytes", len(data), "lines", len(out)-1)
