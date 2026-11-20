import io, re, glob, os
pk = ["v115-suffixlocal","v125-closedglobal","v173-closedattrg","v134-closedlocal","v183-fullwinlocal"]
for p in pk:
    f = "ops/radius/%s/op_kernel/radius.cpp" % p
    if not os.path.exists(f):
        print("== %-18s MISSING" % p); continue
    L = io.open(f, encoding="utf-8").read().splitlines()
    print("=" * 78)
    print("== %s  (%d lines)" % (p, len(L)))
    for i, ln in enumerate(L, 1):
        if "ignSame" in ln and ("&&" in ln or "==" in ln):
            print("  excl L%-4d %s" % (i, ln.strip()))
    for i, ln in enumerate(L, 1):
        if re.search(r"args_\.(seg|ignSame)\s*=", ln):
            print("  gate L%-4d %s" % (i, ln.strip()))
    for i, ln in enumerate(L, 1):
        if re.search(r"(xb|yb)\s*=\s*a\.(px|py)\[", ln) or "seg ?" in ln:
            print("  basis L%-4d %s" % (i, ln.strip()))
