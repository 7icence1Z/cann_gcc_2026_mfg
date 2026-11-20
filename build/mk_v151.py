import io, shutil, os
src = "ops/radius/v125-closedglobal"; dst = "ops/radius/v151-closedby"
if os.path.isdir(dst): shutil.rmtree(dst)
shutil.copytree(src, dst)
p = dst + "/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
old = "        args_.seg = (td.ignoreSame != 0u);"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "        args_.seg = (td.by > 1u);   // [v151] \u95ed\u5408\u6279\u7a97\u5e93\u573a\u666f\u624d\u751f\u6548\uff1aby==1 \u4fdd\u6301\u5168\u91cf\u7a97\uff08\u7528\u4f8b 1 Pass \u7684\u8def\u5f84\uff09", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("v151 kernel bytes:", len(s))
L = s.splitlines()
for k, ln in enumerate(L):
    if "a.px[b" in ln or "args_.seg" in ln or "args_.ignSame" in ln:
        print(k+1, ln.strip()[:110])
