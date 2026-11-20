# -*- coding: utf-8 -*-
import sys, time
sys.path.insert(0,"tools")
import numpy as np
import semlib, radius_ref
out=[]
cls=semlib._local_cases()
maps=0; bad=0; msgs=[]
t0=time.time()
for c in semlib.SUBSPACE:
    rc=c.to_ref()
    if rc is None: continue
    for nm,case in cls:
        a=semlib.run(case,c); b=radius_ref.golden(case,rc)
        maps+=1
        if not np.array_equal(a,b):
            bad+=1
            if len(msgs)<8: msgs.append("%s on %s diff=%d"%(c.slug,nm,int((a!=b).sum())))
out.append("cross-check: %d comparisons, %d mismatches, %.1fs"%(maps,bad,time.time()-t0))
out.extend(msgs)
# also brute force check of radius_ref itself
rc=dict(window='suffix',excl='attrlocal',jframe='global',order='scan',beyond='empty',batch='py',start='px',fill=-1)
n=0;b2=0
for seed in (1,2,3):
    case=radius_ref.gen_case(seed=seed,n=40,m=16,d=2,bx=2,by=2,k=4,r=0.5,ignore_same=True)
    n+=1
    if not np.array_equal(radius_ref.golden(case,rc),radius_ref._golden_bruteforce(case,rc)): b2+=1
out.append("radius_ref bruteforce agree: %d/%d"%(n-b2,n))
open("build/planner/_smoke1.txt","w",encoding="utf-8",newline="\n").write("\n".join(out)+"\n")
print("done")
