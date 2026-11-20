import io, shutil, os
src = "ops/radius/v115-suffixlocal"; dst = "ops/radius/v152-slots"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
k = dst + "/op_kernel/radius.cpp"
s = io.open(k, encoding="utf-8").read()
old = "    const int64_t slot = i * k;"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "    const int64_t slot = (i - yb) * k;   // [v152] \u6279\u5185\u69fd\u4f4d\u57fa\u5740", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
print("kernel patched:", len(s), "B")
