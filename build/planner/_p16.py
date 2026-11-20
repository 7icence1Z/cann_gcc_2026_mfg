# -*- coding: utf-8 -*-
import sys, time
sys.path.insert(0,"tools")
import semlib as S
out=[]
rows=S.load_variant_cells()
rd=[x for x in S.case_readings() if x[1]==2]
for kind in ("generic","wide","adversarial"):
    fam=S.family(kind)
    t0=time.time()
    vs=S.refute(S.REG12, rows, rd, fam)
    alive,kill=S.summarize(vs,S.REG12)
    out.append("="*70)
    out.append("[%s] %d cases, %.1fs => reg12 alive %d/12"%(kind,len(fam),time.time()-t0,len(alive)))
    for c in S.REG12:
        if not kill[c]:
            out.append("   存活 %s"%c.slug)
    for c in S.REG12:
        if kill[c]:
            k=kill[c][0]
            out.append("   被否 %-42s <- %s [%s]"%(c.slug,k[0],k[1]))
open("build/planner/_smoke3.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("ok")
