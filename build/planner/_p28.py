import sys
sys.path.insert(0,"tools")
import semlib as S
rows=S.load_variant_cells("build/semantics_cells.tsv")
rd=[x for x in S.case_readings() if x[1]==2]
for kind in ("generic","wide"):
    fam=S.family(kind)
    for ff in (True,False):
        for mm in (0.0,0.02):
            vs=S.refute(S.REG12, rows, rd, fam, mc_min=mm, fill_filter=ff)
            alive,_=S.summarize(vs,S.REG12)
            print("%-8s fill_filter=%-5s mc_min=%.2f => alive %2d  %s"%(kind,ff,mm,len(alive),",".join(c.slug[:22] for c in alive)))
