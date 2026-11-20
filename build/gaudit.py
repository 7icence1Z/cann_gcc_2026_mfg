import io, os, re
fired = ["v111-xbatch-skip","v114-suffixskip","v116-suffixlocalj","v118-ringsweep","v120-yframej",
         "v128-capfill","v117b-vec-suffix","v115-suffixlocal","v133-vecsync","v135-fillprobe10",
         "v125-closedglobal","v142-bygatedfull","v148-pyslice","v150-fp16arith","v151-closedby",
         "v134-closedlocal","v153-batch-prefilter"]
dirs = os.listdir("ops/radius")
for v in fired:
    d = v if v in dirs else None
    if d is None:
        for x in dirs:
            if x.startswith(v.split("-")[0] + "-"):
                d = x; break
    if d is None:
        print("!! 目录缺失", v); continue
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    if not os.path.isfile(p):
        print("!! 无 kernel", d); continue
    t = io.open(p, encoding="utf-8").read()
    seg = re.findall(r"args_\.seg\s*=\s*([^;]+);", t)
    xe  = re.findall(r"xe\s*=\s*a\.n", t)
    xep = re.findall(r"xe\s*=\s*a\.px\[b\s*\+\s*1\]", t)
    ign = re.findall(r"args_\.ignSame\s*=\s*([^;]+);", t)
    excl = "GLOBAL(j==i)" if re.search(r"\(\s*j\s*\)\s*==\s*i|j\s*==\s*i\b", t) else ("LOCAL((j-xb)==(i-yb))" if re.search(r"\(j\s*-\s*xb\)\s*==\s*\(i\s*-\s*yb\)", t) else ("x" if "ignSame &&" in t else "none"))
    print("%-22s seg=%-28s ign=%-22s xe: suffix=%d closed=%d  excl~%s" % (d, seg[-1].strip() if seg else "-", ign[-1].strip() if ign else "-", len(xe), len(xep), excl))
