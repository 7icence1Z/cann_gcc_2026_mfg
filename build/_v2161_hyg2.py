import hashlib, os, difflib

base = r"ops/radius/v2136-c2-thin-unlock"
new = r"ops/radius/v2161-c4-vecfold"
files = ("op_host/radius.cpp", "op_kernel/radius_tiling.h", "op_kernel/tiling_key_radius.h", "op_kernel/radius.cpp")
tot = 0
for f in files:
    b = open(os.path.join(new, f), "rb").read()
    tot += len(b)
    print("%-30s %7d B  CRLF=%d  md5=%s" % (f, len(b), b.count(b"\r\n"), hashlib.md5(b).hexdigest()))
print("total =", tot)

k = open(os.path.join(new, "op_kernel/radius.cpp"), encoding="utf-8").read()
ka = open(os.path.join(base, "op_kernel/radius.cpp"), encoding="utf-8").read()
kl = k.split("\n")
kal = ka.split("\n")
print("lines %d -> %d ; braces %d/%d" % (len(kal), len(kl), k.count("{"), k.count("}")))
d = list(difflib.unified_diff(kal, kl, lineterm="", n=0))
add = [x for x in d if x.startswith("+") and not x.startswith("+++")]
dele = [x for x in d if x.startswith("-") and not x.startswith("---")]
print("added %d deleted %d" % (len(add), len(dele)))
for pat in ("VECFOLD ①", "VECFOLD ②", "VECFOLD ③", "rfA1 = true", "bool vtile",
            "const int32_t hh", "if (vf1)", "if (vf2)", "if (!vf3)", "if (!kW && !vf3)",
            "if (vfold && !vtile)"):
    hit = 0
    for i, ln in enumerate(kl, 1):
        if pat in ln:
            print("  %-24s L%d" % (pat, i))
            hit = 1
            break
    if not hit:
        print("  %-24s MISSING" % pat)
