import io, pathlib
ROOT = pathlib.Path(r"D:\cann_gcc_2026_mfg"); ops = ROOT/"ops"/"radius"
def rd(p): return io.open(str(p), encoding="utf-8", newline="").read()
def brace(text, anc):
    i = text.index(anc); k = text.index("{", i); d=0
    while k < len(text):
        c=text[k]
        if c=="{": d+=1
        elif c=="}":
            d-=1
            if d==0: return text[i:k+1]
        k+=1
for p in ["v2058-t8-halo2d-ycast","v2068-us4-fast"]:
    t = rd(ops/p/"op_kernel"/"radius.cpp")
    s = brace(t, "__aicore__ inline bool RadiusSmallDirect")
    print(p, "len=%d lines=%d GatherMask=%d tmpB=%d Duplicate=%d Cast=%d" % (len(s), s.count("\n")+1, s.count("GatherMask"), s.count("tmpB"), s.count("Duplicate"), s.count("Cast(")))
