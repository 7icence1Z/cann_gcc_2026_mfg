import pathlib, difflib, re
base = pathlib.Path(r"D:\cann_gcc_2026_mfg\ops\radius")
def load(pkg):
    return (base/pkg/"op_kernel"/"radius.cpp").read_text(encoding="utf-8").split("\n")
def depths(L):
    d=0; out=[]
    for l in L:
        out.append(d)
        s=l.split('//')[0]
        d += s.count('{') - s.count('}')
    return out
def func_of(L,D,ln,based):
    i=min(ln-1,len(L)-1)
    while i>0 and D[i]>based: i-=1
    txt=[]
    j=i
    while j>=0 and len(txt)<4:
        s=L[j].strip()
        if s and not s.startswith('//'): txt.append(s[:95])
        elif txt: break
        j-=1
    return (i+1, " | ".join(reversed(txt)))
pkgs=["v2202-c5-cidfold","v2517-us4defma","v2474-t4tab","v2335-us4-fma","v2323-v2202-best"]
cache={p:load(p) for p in pkgs}
Dcache={p:depths(cache[p]) for p in pkgs}
import statistics
for a,b in [("v2202-c5-cidfold","v2517-us4defma"),("v2323-v2202-best","v2335-us4-fma"),("v2335-us4-fma","v2474-t4tab"),("v2474-t4tab","v2517-us4defma")]:
    la=cache[a]; Da=Dcache[a]
    print(f"\n### {a} -> {b}   (median depth 1000-5000: {statistics.median(Da[1000:5000])})")
    d=list(difflib.unified_diff(la,cache[b],lineterm="",n=0))
    for h in d:
        m=re.match(r'^@@ -(\d+)(?:,(\d+))? ',h)
        if m:
            ln=int(m.group(1))
            print(f"  vL{ln}: {func_of(la,Da,ln,1)}")
