import io
p = r"ops\radius\v178-closedattrl\op_kernel\radius.cpp"
L = io.open(p, encoding="utf-8").read().split("\n")
for i, ln in enumerate(L, 1):
    if ("v173" in ln) or ("v178" in ln) or ("args_.ignSame" in ln) or ("args_.seg =" in ln) or ("C4:" in ln):
        print("L%-4d %s" % (i, ln.rstrip()))
print("---- head 1..24 ----")
for i, ln in enumerate(L[:24], 1):
    print("L%-4d %s" % (i, ln.rstrip()))
