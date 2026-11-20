import io, re
for d in ["v115-suffixlocal", "v22-closedwin", "v84-suffixwin", "v125-closedglobal"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    try:
        L = io.open(p, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        print("MISSING", d); continue
    print("=====", d, len(L))
    for n, l in enumerate(L, 1):
        if re.search(r"ignSame|xb = |xe = |i - yb|j - xb|== i\b|args_\.seg|args_\.ignSame|bx > 1", l):
            print(f"{n}: {l.strip()[:120]}")
