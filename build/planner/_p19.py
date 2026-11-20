import sys, time
sys.path.insert(0,"tools")
import semlib as S
rows=S.load_variant_cells()
rd=[x for x in S.case_readings() if x[1]==2]
fam=S.family("wide")
t0=time.time()
vs=S.refute(S.SUBSPACE, rows, rd, fam)
alive,kill=S.summarize(vs,S.SUBSPACE)
print("verdicts=%d alive=%d  %.1fs"%(len(vs),len(alive),time.time()-t0))
from collections import Counter
c=Counter(v.kind for v in vs if not v.ok)
print("kill kinds",dict(c))
for a in alive[:12]: print("   ",a.slug)
