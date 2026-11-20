import io, os
# 修 mk_v193_v194.py：yj0 必须加在签名**末尾**（与调用点一致），否则参数错位编译失败
p = "build/mk_v193_v194.py"
s = io.open(p, encoding="utf-8").read()
o = """    sig_old = \"\"\"                                       int64_t xj0,
                                       __gm__ uint8_t *xbase,\"\"\"
    sig_new = \"\"\"                                       int64_t xj0, int64_t yj0,
                                       __gm__ uint8_t *xbase,\"\"\""""
n = """    sig_old = \"\"\"                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {\"\"\"
    sig_new = \"\"\"                                       __gm__ int64_t *o0, __gm__ int64_t *o1,
                                       int64_t yj0) {\"\"\""""
assert s.count(o) == 1, "mk 脚本签名锚点 %d" % s.count(o)
s = s.replace(o, n)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("mk_v193_v194.py 已修正：yj0 移到签名末尾")
