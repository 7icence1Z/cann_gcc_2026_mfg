import io
P = "ops/radius/v115-suffixlocal/op_host/radius.cpp"
L = io.open(P, encoding="utf-8").read().splitlines()
print("总行数:", len(L))
print("--- include 区 ---")
for i, l in enumerate(L[:20], 1):
    if l.startswith("#include"): print("%4d %s" % (i, l.strip()))
print("--- 末 14 行 ---")
for i, l in enumerate(L[-14:], len(L) - 13):
    print("%4d %s" % (i, l.rstrip()))
print("--- TilingFunc 里的 return ---")
for i, l in enumerate(L, 1):
    if "return" in l and ("SUCCESS" in l or "GRAPH" in l or "ge::" in l):
        print("%4d %s" % (i, l.strip()))
