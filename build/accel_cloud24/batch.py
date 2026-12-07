"""Exact multi-batch fixtures for timing small paths with a driver that reads pointer lengths."""
from pathlib import Path
import sys
import numpy as np

tag, dtype, radius, directory=sys.argv[1:]
p=Path(directory)
t=np.float16 if dtype=="fp16" else np.float32
r=np.float32(radius)
rng=np.random.RandomState(178)
n,m,k=448,20,8
x=(rng.rand(n,2)*10).astype(t)
y=(rng.rand(m,2)*10).astype(t)
# Missing x-batch has no matching point, including under the legacy fallback.
px=[0,n//2,n] if tag=="c2batch" else [0,n]
py=[0,8,m]
if len(px)==3: x[n//2:]+=40
y[8:]+=40
ref=np.full((2,m,k),-1,np.int64)
for b,(start,stop) in enumerate(zip(py,py[1:])):
    if b+1>=len(px): continue
    for i in range(start,stop):
        v=(x[px[b]:px[b+1]].astype('f4')-y[i].astype('f4'))**2
        ids=np.flatnonzero(v[:,0]+v[:,1]<=r*r)[:k]+px[b]
        ref[0,i,:len(ids)]=i
        ref[1,i,:len(ids)]=ids
for name,arr in (('x',x),('y',y),('ptrx',np.array(px,'i8')),('ptry',np.array(py,'i8')),('ref',ref)):
    arr.tofile(p/(name+'.bin'))
(p/'r.txt').write_text(radius+'\n')
print(tag,'fill',np.count_nonzero(ref[1]>=0)/float(m*k))
