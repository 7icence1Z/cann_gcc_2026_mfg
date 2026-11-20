# -*- coding: utf-8 -*-
import sys, time
sys.path.insert(0,"tools")
import semlib as S
out=[]
rows=S.load_variant_cells()
out.append("variants=%d, with cell=%d, probe=%d"%(len(rows),sum(1 for r in rows.values() if r.cell),sum(1 for r in rows.values() if r.probe)))
rd=S.case_readings()
out.append("readings=%d"%len(rd))
fam=S.family("generic")
t0=time.time()
vs=S.refute(S.REG12, rows, [x for x in rd if x[1]==1], fam, mc=False)
alive,kill=S.summarize(vs,S.REG12)
out.append("case1-only: verdicts=%d alive=%d (%.1fs)"%(len(vs),len(alive),time.time()-t0))
t0=time.time()
vs2=S.refute(S.REG12, rows, [x for x in rd if x[1]==2], fam)
alive2,kill2=S.summarize(vs2,S.REG12)
out.append("case2-only: verdicts=%d alive=%d (%.1fs)"%(len(vs2),len(alive2),time.time()-t0))
for c in S.REG12:
    st="存活" if not kill2[c] else "被否"
    out.append("  %-46s %s"%(c.slug,st))
    for (tag,kind,why) in kill2[c][:3]:
        out.append("       - %s [%s] %s"%(tag,kind,why[:150]))
open("build/planner/_smoke2.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("ok")
