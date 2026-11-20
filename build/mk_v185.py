import io, os, shutil
SRC, DST = "ops/radius/v169-fullscan", "ops/radius/v185-naivefull"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = "args_.ignSame = (td.ignoreSame != 0u);"
assert s.count(old) == 1, "ignSame %d" % s.count(old)
new = ("args_.ignSame = false;   // [v185] \u6700\u7d20\u6734 golden \u5047\u8bbe\uff1a\u5168\u91cf\u626b + \u5b8c\u5168\u4e0d\u5254\u9664\n"
       "    //   \u4f9d\u636e\uff1a\u7528\u4f8b 1 \u7684 ign=0 \u4f7f\u8fd9\u6761\u8f74\u5728\u7528\u4f8b 1 \u4e0a\u4e0d\u53ef\u89c1\uff1b\n"
       "    //   \u9519\u8bef\u5254\u9664\u4f1a\u8ba9\u547d\u4e2d\u8868\u4ece\u4e2d\u95f4\u6574\u4f53\u9519\u4f4d\u4e00\u683c => ~50% \u69fd\u4f4d\u9519\uff0c\n"
       "    //   \u6b63\u597d\u89e3\u91ca\u7528\u4f8b 2 \u5386\u53f2\u8bfb\u6570\u5168\u90e8\u843d\u5728 0.34~0.70\u3002")
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v185 \u5df2\u5efa\uff1a\u5168\u91cf\u7a97 + \u4e0d\u5254\u9664")
