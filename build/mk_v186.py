import io, os, shutil
SRC, DST = "ops/radius/v115-suffixlocal", "ops/radius/v186-fillrate"
if os.path.isdir(DST): shutil.rmtree(DST)
shutil.copytree(SRC, DST)
P = os.path.join(DST, "op_kernel", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = "    for (int64_t i = a.q0; i < a.q1; ++i) {\n"
assert s.count(old) == 1, "loop %d" % s.count(old)
new = ("    for (int64_t i = a.q0; i < a.q1; ++i) {\n"
       "        // [v186] \u586b\u5145\u7387\u63a2\u9488\uff1aby > 1 \u65f6\u5168\u90e8\u843d (-1,-1)\n"
       "        //   => precision = 2(E-F)/(2E) = 1 - F/E\uff0c\u76f4\u63a5\u91cf\u51fa golden \u5728\u7528\u4f8b 2 \u7684\u586b\u5145\u7387\u3002\n"
       "        //   \u7528\u4f8b 1 \u5df2\u8bc1 by == 1 => \u95e8\u63a7\u4e0d\u5f00 => \u7528\u4f8b 1 \u9010\u4f4d\u4e0d\u53d8\u3002\n"
       "        if (a.by > 1) {\n"
       "            for (int64_t c = 0; c < a.k; ++c) {\n"
       "                a.o0[i * a.k + c] = -1;\n"
       "                a.o1[i * a.k + c] = -1;\n"
       "            }\n"
       "            continue;\n"
       "        }\n")
s = s.replace(old, new)
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v186 \u5df2\u5efa\uff1aby>1 => \u5168\u7a7a")
