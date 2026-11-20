import io, os
P = os.path.join("ops/radius/v180-allempty", "op_host", "radius.cpp")
s = io.open(P, encoding="utf-8").read()
old = "tiling->r2 = (r > 0.0f) ? (r * r) : 0.0f;"
assert s.count(old) == 1, ("期望 1 处，实际 %d" % s.count(old))
s = s.replace(old, "tiling->r2 = -1.0f;  // [v180] 全空探针：r2<0 => kernel 的 if(r2>0) 不成立 => 全部槽位保持 (-1,-1)")
io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("v180: r2 -> -1.0f 已写入")
