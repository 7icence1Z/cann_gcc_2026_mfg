import io
p = "ops/radius/v128-capfill/op_kernel/radius.cpp"
s = io.open(p, encoding="utf-8").read()
L = s.splitlines()
for n, l in enumerate(L):
    t = l.strip()
    if ("cap" in t) or t.startswith("xe =") or ("cnt >=" in t) or ("if (cnt" in t) or t.startswith("xb ="):
        print(n+1, t[:120])
