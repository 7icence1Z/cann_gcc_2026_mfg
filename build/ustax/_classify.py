import pathlib, difflib, re
base = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius")
def load(pkg):
    p = base/pkg/"op_kernel"/"radius.cpp"
    return p.read_text(encoding="utf-8").split("\n")
def depths(L):
    d=0; out=[]
    for l in L:
        out.append(d)
        # strip strings/comments crudely
        s=l.split('//')[0]
        d += s.count('{') - s.count('}')
    return out
def func_of(L,D,ln):
    # walk back to line with depth 0
    i=ln-1
    while i>=0 and D[i]>0: i-=1
    # now find sig: from i backward, gather contiguous declaration lines
    j=i
    while j-1>=0 and (L[j-1].strip().startswith('template') or L[j-1].strip()=='' or L[j-1].strip().startswith('//')):
        j-=1
    return i+1, L[i].strip()[:100]
pkgs=["v2202-c5-cidfold","v2323-v2202-best","v2335-us4-fma","v2474-t4tab","v2517-us4defma","v2499-c3off","v2522-entboot"]
cache={p:(load(p)) for p in pkgs}
for a,b in [("v2202-c5-cidfold","v2517-us4defma"),("v2202-c5-cidfold","v2474-t4tab"),("v2323-v2202-best","v2335-us4-fma"),("v2335-us4-fma","v2474-t4tab"),("v2474-t4tab","v2517-us4defma")]:
    la,lb=cache[a],cache[b]
    Da=depths(la)
    d=list(difflib.unified_diff(la,lb,lineterm="",n=0))
    print(f"\n### {a} -> {b}")
    for h in d:
        m=re.match(r'^@@ -(\d+)(?:,(\d+))? ',h)
        if m:
            ln=int(m.group(1))
            f=func_of(la,Da,min(ln,len(la)))
            print(f"  old L{ln}: {f}")
