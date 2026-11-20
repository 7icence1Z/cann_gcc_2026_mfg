import io, re, os
for d in ["v84-suffixwin", "v97-ignsame", "v114-suffixskip", "v126-localgate", "v22", "v125-closedglobal"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    if not os.path.exists(p): print(d, "MISSING"); continue
    for n, l in enumerate(io.open(p, encoding="utf-8").read().splitlines(), 1):
        if re.search(r"args_\.(seg|ignSame)\s*=", l):
            print(f"{d}:{n}: {l.strip()[:120]}")
