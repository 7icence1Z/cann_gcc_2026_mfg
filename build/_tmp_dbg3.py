import io,sys
sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
hdr=[i for i,l in enumerate(L) if "用例" in l and "PAR" in l]
for i in hdr: print("HDR:",L[i])
for l in L:
    if l.split()[:1]==["c2-de-k32-nig-bx4by1"] or l.split()[:1]==["c2-sp-k32-nig-bx4by4"]:
        print(l.rstrip())
