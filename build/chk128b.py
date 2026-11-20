import io
for d in ["v128-capfill", "v129-cap40", "v130-cap52"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    s = io.open(p, encoding="utf-8").read()
    print("==", d)
    for n, l in enumerate(s.splitlines()):
        t = l.strip()
        if "kc =" in t or "kc=" in t or ("int64_t kc" in t):
            print("  ", n+1, t[:120])
    # NOTES 里的关键行
    import os
    np_ = "ops/radius/%s/NOTES.md" % d
    if os.path.exists(np_):
        for l in io.open(np_, encoding="utf-8").read().splitlines()[:14]:
            print("   >", l.strip()[:110])
