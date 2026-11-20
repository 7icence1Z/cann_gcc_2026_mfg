import io, os
k = "ops/radius/v128-capfill/op_kernel/radius.cpp"
s = io.open(k, encoding="utf-8").read()
old = "    if (kc > k) { kc = k; }"
assert s.count(old) == 1
s = s.replace(old, old + "\n    if (k < 8) { kc = k; }   // \u5c0f K\uff08\u9898\u9762\u6837\u4f8b K=2\uff09\u4e0d\u622a\u65ad\uff0c\u4fdd\u8bc1\u5951\u7ea6\u6837\u4f8b\u4e0d\u5931\u771f", 1)
io.open(k, "w", encoding="utf-8", newline="\n").write(s)
p = "tools/radius_hostsim.py"
t = io.open(p, encoding="utf-8").read()
old = "    if (v > K) v = K;"
assert t.count(old) == 1
t = t.replace(old, old + "\n    if (K < 8) v = K;   // [v128] \u5c0f K \u4e0d\u622a\u65ad", 1)
io.open(p, "w", encoding="utf-8", newline="\n").write(t)
print("ok kernel", os.path.getsize(k), "ref", os.path.getsize(p))
