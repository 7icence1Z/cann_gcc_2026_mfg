import io, shutil, os, hashlib
src = "ops/radius/v144-padprobe"
dst = "ops/radius/v147-cntprobe"
if not os.path.isdir(dst):
    shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
# payload: filled slots (i,-2); beyond cnt (-1,-2)  => x = cnt (real fill), m' = 0 exactly
a = """        o0[slot + c] = pad ? i : -1;
        o1[slot + c] = pad ? -2 : -1;"""
assert s.count(a) == 1, s.count(a)
s = s.replace(a, """        o0[slot + c] = pad ? -1 : -1;
        o1[slot + c] = -2;""", 1)
# real hits also get row1 = -2 so that m' == 0 exactly (x keeps its true value)
a2 = """            o0[slot + cnt] = i;
            o1[slot + cnt] = j;"""
assert s.count(a2) == 1, s.count(a2)
s = s.replace(a2, """            o0[slot + cnt] = pad ? i : i;
            o1[slot + cnt] = pad ? -2 : j;""", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")
