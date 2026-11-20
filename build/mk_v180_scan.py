import io, os, re, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v180-allempty"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_host", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
print("--- 含 r2 的行 ---")
for i, l in enumerate(s.splitlines(), 1):
    if "r2" in l:
        print("%4d %s" % (i, l.rstrip()))
pat = re.compile(r"args_\.r2\s*=\s*[^;]+;")
m = pat.findall(s)
print("匹配数:", len(m), m)
