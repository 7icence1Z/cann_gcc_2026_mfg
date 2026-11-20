import io
p = "ops/radius/v118-ringsweep/op_kernel/radius.cpp"
t = io.open(p, encoding="utf-8").read()
old = "radius_done:\n}"
assert t.count(old) == 1, t.count(old)
t = t.replace(old, "radius_done: ;\n}", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("已修：radius_done: ;")
# 自检：确认没有别的"标签紧贴右括号"
import re
bad = re.findall(r"^\s*\w+:\s*\n\s*\}", t, re.M)
print("残留的标签贴 } 处数:", len(bad))
