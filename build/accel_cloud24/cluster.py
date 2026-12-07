"""Produce a deterministic >8192-row single-cell case and its first-K oracle."""
from pathlib import Path
import sys
import numpy as np

dest=Path(sys.argv[1])
dest.mkdir(exist_ok=True,parents=True)
n,m,k=16384,10000,8
x=np.full((n,2),4,np.float32)
x[:24]=0
x[:24,0]=np.linspace(.125,0,24,dtype=np.float32)
y=np.zeros((m,2),np.float32)
y[::31]=4
y[-1]=4
result=np.full((2,m,k),-1,np.int64)
result[0]=np.arange(m)[:,None]
result[1]=np.where(y[:,0,None]==0,np.arange(k),24+np.arange(k))
assert (y[:,0]==0).sum()>8192
for name,arr in (("x",x),("y",y),("ptrx",np.array([0,n],"i8")),
                 ("ptry",np.array([0,m],"i8")),("ref",result)):
    arr.tofile(dest/(name+".bin"))
(dest/"r.txt").write_text("0.125\n")
print("one cell contains",int((y[:,0]==0).sum()),"queries; descending hit distances")
