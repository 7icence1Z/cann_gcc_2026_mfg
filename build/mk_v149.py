import io, shutil, os
src = "ops/radius/v148-pyslice"; dst = "ops/radius/v149-pyslice-strict"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = """        if ((b + 1) < a.by) {
            xb = a.py[b];
            xe = a.py[b + 1];
        }"""
assert s.count(old) == 1, s.count(old)
new = """        // [v149] \u7eaf\u5207\u7a97\uff1a\u672b\u6279\u4e5f\u622a\u5230 py[by]\uff08= M\uff09\uff0c\u4e0e\u201cx[py[b]:py[b+1]]\u2019\u9010\u5b57\u4e00\u81f4\u3002
        //   \u98ce\u9669\uff1a\u82e5 case 1 \u7684 M < N\uff0c\u4f1a\u622a\u6389\u5c3e\u90e8\u547d\u4e2d \u21d2 case 1 \u5371\u9669\u3002\u4ec5\u5728 v148 \u8bfb\u51fa\u5927\u6da8\u540e\u624d\u5347\u7ea7\u5230\u672c\u4ef6\u3002
        if (b < a.by) {
            xb = a.py[b];
            xe = a.py[b + 1];
        }"""
s = s.replace(old, new, 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("kernel:", len(s), "bytes")
