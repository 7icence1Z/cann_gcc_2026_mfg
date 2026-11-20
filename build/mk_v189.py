import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v189-suffixnoign"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = "args_.ignSame = (td.ignoreSame != 0u);"
assert s.count(old) == 1, "ign %d" % s.count(old)
s = s.replace(old, "args_.ignSame = false;   // [v189] \u5254\u9664\u8f74\u5168\u5173")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v189 \u5df2\u5efa\uff1a\u540e\u7f00\u7a97 + \u4e0d\u5254\u9664")
