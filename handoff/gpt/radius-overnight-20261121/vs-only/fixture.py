"""Deterministic full-output replay for v468 vector-to-scalar wait coverage."""
import argparse
import hashlib
from pathlib import Path
import numpy as np

N,M,D,R=5800,240,2,np.float32(.25)


def build(dtype):
    k = 32 if dtype=='fp32' else 64
    dt = '<f4' if dtype=='fp32' else '<f2'
    rng=np.random.default_rng(503)
    x=np.empty((N,D),np.float32)
    x[:,0]=32
    x[:,1]=1
    # Four track labels, alternating neighboring queries with disjoint hit
    # lists. A dense track retires early, two unsaturated tracks contribute
    # throughout X, and the last track always pads. Hit lists have distinct
    # coordinate signs as well as disjoint original j.
    slots=rng.permutation(N)
    pos=0
    for val,num in [(0,k-1),(2,k*4),(4,k-3)]:
        h=slots[pos:pos+num]
        pos+=num
        x[h,0]=val
        x[h,1]=np.resize(np.asarray([-.25,.125,.25,0],np.float32),len(h))
    y=np.zeros((M,D),np.float32)
    y[:,0]=2*(np.arange(M)%4)
    x=x.astype(dt); y=y.astype(dt)
    xx,yy=x.astype(np.float32),y.astype(np.float32)
    rows=np.full((2,M,k),-1,dtype='<i8')
    for i,q in enumerate(yy):
        d=np.subtract(xx,q,dtype=np.float32)
        s=np.multiply(d,d,dtype=np.float32)
        h=np.nonzero(np.add(s[:,0],s[:,1],dtype=np.float32)<=R*R)[0][:k]
        assert len(h)==(k-1,k,k-3,0)[i%4]
        rows[0,i,:len(h)],rows[1,i,:len(h)]=i,h
    assert not set(rows[1,0,:k-1]) & set(rows[1,2,:k-3])
    return {'x.bin':x.tobytes(),'y.bin':y.tobytes(),
            'ptrx.bin':np.asarray([0,N],dtype='<i8').tobytes(),
            'ptry.bin':np.asarray([0,M],dtype='<i8').tobytes(),
            'ref.bin':rows.tobytes()},k


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('out',type=Path)
    p.add_argument('dtype',choices=('fp32','fp16'))
    a=p.parse_args()
    blobs,k=build(a.dtype)
    a.out.mkdir(parents=True,exist_ok=True)
    for n,b in blobs.items():
        (a.out/n).write_bytes(b)
        print(n,len(b),hashlib.sha256(b).hexdigest())
    print(a.dtype,f'PASS N={N} M={M} D={D} K={k} hits={(3*k-4)*(M//4)}; NumPy FP32 oracle')
