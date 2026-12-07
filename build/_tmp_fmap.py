import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
for pkg in ("v2136-c2-thin-unlock","v2154-us4-turbo"):
    L=io.open("ops/radius/%s/op_kernel/radius.cpp"%pkg,encoding="utf-8").read().split("\n")
    print("=== "+pkg, "lines=",len(L))
    for i,l in enumerate(L,1):
        if re.match(r"^(__aicore__|\[\[|#pragma|template|static|inline|__attribute__)", l) or re.match(r"^[A-Za-z_][A-Za-z0-9_:<>\*&\s]*\s+[A-Za-z_][A-Za-z0-9_]*\s*\(", l):
            if ";" not in l.rstrip()[-1:] and ("(" in l) and not l.strip().startswith("//"):
                print("  %5d %s"%(i,l.strip()[:110]))
