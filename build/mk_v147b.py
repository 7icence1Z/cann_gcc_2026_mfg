import io, re, shutil, os
src = "ops/radius/v144-padprobe"; dst = "ops/radius/v147-cntprobe"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
pat = re.compile(r"o1\[slot \+ cnt\] = (j(?: \+ \d)?);")
s, n = pat.subn(lambda m: "o1[slot + cnt] = pad ? -2 : (" + m.group(1) + ");", s)
print("hit-append rewritten:", n)
assert n == 5, n
a = """        o0[slot + c] = pad ? i : -1;
        o1[slot + c] = pad ? -2 : -1;"""
assert s.count(a) == 1, s.count(a)
s = s.replace(a, """        o0[slot + c] = -1;
        o1[slot + c] = pad ? -2 : -1;""", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes:", len(s))
