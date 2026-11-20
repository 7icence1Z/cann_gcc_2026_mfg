import io
for d in ["v115-suffixlocal"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    for n, l in enumerate(io.open(p, encoding="utf-8").read().splitlines(), 1):
        if "args_.seg" in l or "args_.ignSame" in l:
            print(f"{n}: {l.strip()[:120]}")
