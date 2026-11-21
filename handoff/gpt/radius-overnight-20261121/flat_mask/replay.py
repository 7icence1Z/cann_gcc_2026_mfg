"""Evaluate exact one-plane finite-float encoding and checked flat A2 gather offsets."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'inverse_rint'))
from verify import old,axis,cloud,nearest
import numpy as np

def flat_lookup(axes,rx,cap=8192):
    a,b=axes; sx=len(a[2]); sy=len(b[2])
    # Index zero is the empty sentinel. Pad table to 32 B; check physical budget.
    lanes=(1+sx*sy+7)//8*8
    if lanes*4>cap:return None,lanes*4
    grid=np.empty(lanes,np.uint32);grid.fill(0x3f800000)
    grid[1:1+sx*sy]|=(a[2][:,None]&b[2][None,:]).ravel()
    xx=rx[:,0]-a[0]; yy=rx[:,1]-b[0]
    valid=(0<=xx)&(xx<sx)&(0<=yy)&(yy<sy)
    ix=np.zeros(len(rx),np.uint32)
    ix[valid]=(1+xx[valid]*sy+yy[valid])*4 # Gather byte offsets.
    guarded=grid.view(np.float32)[ix//4].view(np.uint32)
    assert np.all(np.isfinite(grid.view(np.float32))) and np.all((guarded >> 16) == 0x3f80)
    return (guarded&65535).astype(np.uint16),lanes*4

def case(r,half,seed):
    g=np.random.default_rng(seed); x=cloud(g,5700,half); y=cloud(g,256,half)
    r2=np.float32(r)*np.float32(r)
    e=(int(np.float32(r2).view(np.uint32))//(1<<23)+1)//2-63
    keys=np.floor(np.ldexp(y.astype(np.float64),-e)).astype('int64')//2
    rx=nearest(x,e)
    # Out-of-range sentinel controls (all integer within guard).
    rx=np.vstack([rx,[-2**19,-2**19],[2**19,2**19],[-2**19,2**19],[2**19,-2**19]])
    admitted=0; table=[]; checked=0
    for i in np.array_split(np.arange(len(y)),40):
        cells=list(dict.fromkeys(map(tuple,keys[i])))
        ab=[axis([int(a[d]) for a in cells]) for d in (0,1)]
        expected=old.indexed(ab[0],rx[:,0])[0]&old.indexed(ab[1],rx[:,1])[0]
        result,bytes_=flat_lookup(ab,rx)
        table.append(bytes_)
        if result is not None:
            admitted+=1; checked+=len(result)
            assert np.array_equal(result,expected) and not np.any(result[-4:])
    print(r,half,admitted,min(table),max(table),checked)

if __name__=='__main__':
    print('r, half, owners_admitted_of_40, min_table_bytes, max_table_bytes, checked_masks')
    for args in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:case(*args)
