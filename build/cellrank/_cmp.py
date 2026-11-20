import io, os
pkgs = ["v114-suffixskip","v125-closedglobal","v151-closedby","v173-closedattrg","v115-suffixlocal"]
for v in pkgs:
    p = os.path.join("ops","radius",v,"op_kernel","radius.cpp")
    if not os.path.exists(p):
        print("=== %s MISSING" % v); continue
    L = io.open(p, encoding="utf-8", errors="replace").read().split("\n")
    print("="*20, v)
    for i, ln in enumerate(L, 1):
        s = ln.strip()
        if ("ignSame && " in s) or ("xb = a.px" in s) or ("xe = a.px" in s) or ("xe = a.n" in s) \
           or ("xe = 0" in s) or ("b < a.bx" in s) or ("b < a.by" in s) or ("args_.seg =" in s) \
           or ("const int64_t yb" in s) or ("xn = a.px" in s):
            print("  L%-4d %s" % (i, s))
