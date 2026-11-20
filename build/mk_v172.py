import io, os, shutil, sys
SRC, DST = "ops/radius/v134-closedlocal", "ops/radius/v172-closedlocalbx"
if not os.path.isdir(DST):
    shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = "args_.seg = (ignoreSame != 0u)"
if s.count(old) != 1:
    for ln in s.splitlines():
        if "args_.seg" in ln:
            print("   现有写法:", ln.strip())
    sys.exit("门控不是预期写法，停止")
s = s.replace(old, "args_.seg = (td.bx > 1u)")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v172: args_.seg 由 ignoreSame!=0 改为 bx>1（多批路径必然开启）")
