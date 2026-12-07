from pathlib import Path
def hunk(p, endmark="if (e < ntab) { ix.SetValue(e, e * st); }"):
    L = Path(p).read_text(encoding="utf-8", newline="").split("\n")
    st = next(i for i,x in enumerate(L) if x.strip()=="const uint32_t st = (uint32_t)(DD * 4);")
    en = next(i for i,x in enumerate(L) if x.strip()==endmark)
    aifs = [i for i,x in enumerate(L) if x.strip()=="#if !NRC_GM_PLANE" and i < st]
    j = aifs[-1]
    return L[j:en+2]
a = hunk("ops/radius/v870-slim-mech/op_kernel/radius.cpp")
b = hunk("ops/radius/v940-c2vec/op_kernel/radius.cpp")
print("v870 hunk lines", len(a), "bytes", sum(len(x.encode())+1 for x in a))
print("v940 hunk lines", len(b), "bytes", sum(len(x.encode())+1 for x in b))
for i,(x,y) in enumerate(zip(a,b)):
    mark = "" if x==y else "   <<< DIFF"
    print(i, len(x.encode()), len(y.encode()), mark)
    if x!=y:
        print("  870:", x)
        print("  940:", y)
# 也被替换的两行
for p,name in (("ops/radius/v870-slim-mech/op_kernel/radius.cpp","870"),("ops/radius/v940-c2vec/op_kernel/radius.cpp","940")):
    L = Path(p).read_text(encoding="utf-8", newline="").split("\n")
    ia = next(i for i,x in enumerate(L) if "ix64(" in x)
    ib = next(i for i,x in enumerate(L) if "(void)oIX;" in x)
    print(name, "ix64line", len(L[ia].encode()), repr(L[ia][:60]))
    print(name, "oIXline ", len(L[ib].encode()), repr(L[ib][:60]))
