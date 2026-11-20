# -*- coding: utf-8 -*-
import sys
sys.path.insert(0,"tools")
import semlib as S
rows=S.load_variant_cells()
cand=S.cell("suffix","ptr_y","global","on","row1local","scan","le","r","neg1")
v=rows["v116-suffixlocalj"].cell
print("cand",cand.slug); print("v116",v.slug)
for kind in ("generic","wide"):
    fam=S.family(kind)
    ps=[]
    for nm,case in fam:
        p=S.precision(S.run(case,cand),S.run(case,v))
        ps.append("%s ign=%d p=%.4f"%(nm,int(case.ignore_same),p))
    print(kind)
    for x in ps: print("   ",x)
