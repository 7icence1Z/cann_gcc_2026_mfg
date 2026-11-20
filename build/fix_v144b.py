import io
p = "ops/radius/v144-padprobe/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
a1 = """                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {"""
assert s.count(a1) == 1, s.count(a1)
s = s.replace(a1, """                                       float r2, int64_t k, bool ignSame, bool pad,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {""", 1)
a2 = "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);"
assert s.count(a2) == 1, s.count(a2)
s = s.replace(a2, "RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.probePad, a.o0, a.o1);", 1)
a3 = """        o0[slot + c] = a.probePad ? i : -1;
        o1[slot + c] = a.probePad ? -2 : -1;"""
assert s.count(a3) == 1, s.count(a3)
s = s.replace(a3, """        o0[slot + c] = pad ? i : -1;
        o1[slot + c] = pad ? -2 : -1;""", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s))
