"""Small deterministic FP16 Radius correctness replay (not a Judge case)."""
import hashlib
import math
import struct
import sys
from pathlib import Path
N,M,D,K,R=5800,240,2,64,0.25
SEAM=(2047,2048,4095,4096)
def gen():
    order=[(1667*t+33)%N for t in range(N)]
    assert math.gcd(1667,N)==1
    for k,j in enumerate(SEAM):
        p=order.index(j)
        order[k],order[p]=order[p],order[k]
    x=[None]*N
    y=[(2*i,0.) for i in range(M)]
    p=0
    for i in range(M):
        for t in range(70 if i<16 else 20):
            x[order[p]]=(2*i,(0.,0.2498779296875,0.25)[t%3])
            p+=1
    for i in range(200):
        x[order[p]]=(2*i,0.250244140625)
        p+=1
    assert p==N
    data={name:b''.join(struct.pack('<2e',*v) for v in z) for name,z in (('x.bin',x),('y.bin',y))}
    xx=list(struct.iter_unpack('<2e',data['x.bin']))
    yy=list(struct.iter_unpack('<2e',data['y.bin']))
    # Squares and sum are explicitly rounded to binary32, after subtraction.
    f=lambda z:struct.unpack('<f',struct.pack('<f',z))[0]
    rows=[[],[]]; hist=[]; bound=[]
    for i,(a,b) in enumerate(yy):
        # For this fixture x-coordinate separation of 2 alone excludes
        # every other track. Compute exact rounded squared sum on same track.
        h=[]
        for j,(xx0,xx1) in enumerate(xx):
            dx=f(xx0-a)
            if abs(dx)>R:continue
            dy=f(xx1-b)
            if f(f(dx*dx)+f(dy*dy))<=R*R:h.append(j)
        bound.extend(j for j in h if xx[j][1]==R)
        h=h[:K];hist.append(h)
        rows[0]+=[i]*len(h)+[-1]*(K-len(h))
        rows[1]+=h+[-1]*(K-len(h))
    assert set(SEAM)<=set(hist[0])
    assert sum(map(len,hist))==5504 and len(bound)>0
    assert sum(len(h)==K and h[-1]>=4096 for h in hist)==16
    assert all(j not in rows[1] for j in order[-200:])
    data.update({'ptrx.bin':struct.pack('<2q',0,N),'ptry.bin':struct.pack('<2q',0,M),
                 'ref.bin':struct.pack('<%dq'%(2*M*K),*(rows[0]+rows[1]))})
    return data
if __name__=='__main__':
    root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
    for name,value in gen().items():
        (root/name).write_bytes(value)
        print(name,len(value),hashlib.sha256(value).hexdigest())
    print('PASS FP16 fixture: hits=5504 pad=9856/row third-tile-Kth=16')
