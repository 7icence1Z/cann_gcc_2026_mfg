import sys
sys.path.insert(0,"tools")
import semlib as S
rows=S.load_variant_cells("build/semantics_cells.tsv")
rd=[x for x in S.case_readings() if x[1]==2]
fam=S.family("wide")
vs=S.refute(S.REG12, rows, rd, fam, mc_min=0.0)
alive,kill=S.summarize(vs,S.REG12)
out=[]
out.append("mc_min=0 => alive %d/12"%len(alive))
for c in S.REG12:
    ks=[v for v in vs if v.cand==c and not v.ok]
    if not ks:
        out.append("  存活 %s"%c.slug); continue
    ks.sort(key=lambda v: v.kind)
    out.append("  被否 %-42s %s"%(c.slug, "; ".join("%s|%s|%s"%(v.kind,v.reading,v.reason) for v in ks[:2])))
open("build/planner/_reg12.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("ok")
