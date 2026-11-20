import io, difflib
base = io.open("ops/radius/v115-suffixlocal/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for pk in ["v169-fullscan", "v185-naivefull"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % pk
    o = io.open(p, encoding="utf-8").read().splitlines()
    print("="*70); print("== %s" % pk)
    for ln in difflib.unified_diff(base, o, "v115", pk, n=2, lineterm=""):
        print(ln)
    print("-- host: seg / ignSame / dtype --")
    h = io.open("ops/radius/%s/op_host/radius.cpp" % pk, encoding="utf-8").read().splitlines()
    for i, ln in enumerate(h, 1):
        s = ln.strip()
        if ("args_.seg" in s) or ("ignSame" in s) or ("isFp16" in s):
            print("  %4d  %s" % (i, s[:130]))
