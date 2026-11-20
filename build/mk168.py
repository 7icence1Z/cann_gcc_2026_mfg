import io, os, shutil
src, dst = "ops/radius/v115-suffixlocal", "ops/radius/v168-lastxwin"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
kp = os.path.join(dst, "op_kernel", "radius.cpp")
s = io.open(kp, encoding="utf-8").read()

old = """            } else {
                xb = 0;
                xe = 0;
            }"""
assert s.count(old) == 1, s.count(old)
new = """            } else {
                // [v168] 原代码 xb=0, xe=0 ⇒ b >= bx 的整段查询全部输出 (-1,-1)。
                //   探针实测 by > bx（code=6 的 bit1），若这些 y-batch 非空，就是 ~29% 的查询白丢。
                //   改成"沿用最后一个 x batch 的后缀窗"：空 batch 时是 no-op，非空时给出合理窗口。
                xb = a.px[a.bx - 1];
                xe = a.n;
            }"""
s = s.replace(old, new)
# 同步更新文件头注释
s = s.replace("//   C2 d2", "//   [v168] b >= bx 的窗口从 xe=0 改为沿用最后一个 x batch 的后缀窗\n//   C2 d2", 1)
io.open(kp, "w", encoding="utf-8", newline="\n").write(s)
print("kernel bytes =", len(s.encode("utf-8")))
for ln, line in enumerate(s.splitlines(), 1):
    if 218 <= ln <= 236:
        print("  %4d| %s" % (ln, line))
