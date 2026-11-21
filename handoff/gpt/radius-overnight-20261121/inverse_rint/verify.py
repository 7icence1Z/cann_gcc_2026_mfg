"""Compare nearest-even key with exact half-grid on complete ordered candidates."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'inverse_half'))
import axes as old
import numpy as np

def axis(keys):
    lo=min(keys); hi=max(keys)+1
    if hi-lo+1>old.SPAN_MAX: return None
    vals=np.zeros(hi-lo+1,np.uint16)
    for c,k in enumerate(keys):
        a=k-lo; vals[a:a+2] |= 1<<c
    return lo,hi,vals

def nearest(x,h_exp):
    # binary32 scaling, with input/output flush-to-zero emulated for the key.
    tiny=np.finfo(np.float32).tiny
    nx=np.where(np.abs(x)<tiny,np.float32(0),x)
    z=np.multiply(nx,np.float32(2.**(-h_exp-1)),dtype=np.float32)
    return np.rint(np.where(np.abs(z)<tiny,np.float32(0),z)).astype(np.int64)

def sentinel_key(z,lo,hi):
    # Raw nonfinites are rejected earlier. These may include infinite scaled
    # values from finite raw points; explicit comparison chooses empty guard.
    assert np.all(~np.isnan(z))
    return np.rint(np.clip(z,lo-1,hi+1)).astype(np.int64)

def exercise(x,y,r,k,owners,ign=False):
    r2=np.float32(r)*np.float32(r)
    assert np.isfinite(r2) and r2>=np.finfo(np.float32).tiny
    e=(int(np.float32(r2).view(np.uint32))//(1<<23)+1)//2-63
    assert -62<=e<=63 and 2.**(e*2)>float(r2)
    half=np.floor(np.ldexp(x.astype(np.float64),-e)).astype('int64')
    full=np.floor(np.ldexp(y.astype(np.float64),-e)).astype('int64')//2
    # Choose the exactly same full-cell groups; only the X lookup changes.
    rx=nearest(x,e)
    exact_scaled=np.ldexp(x.astype(np.float64),-e-1)
    assert np.array_equal(rx,np.rint(exact_scaled).astype(np.int64))
    tie=(np.remainder(exact_scaled,1)==.5)
    assert np.all((rx==(half+1)//2)|tie)
    mask_diffs=rows=am=nm=0
    for ids in np.array_split(np.arange(len(y)),owners):
        groups={}
        for q in ids: groups.setdefault(tuple(full[q]),[]).append(int(q))
        cells=list(groups)
        aa=[old.axis([int(a[d]) for a in cells]) for d in (0,1)]
        bb=[axis([int(a[d]) for a in cells]) for d in (0,1)]
        assert all(z is not None for z in aa+bb)
        am=max(am,sum(v[2].nbytes for v in aa)); nm=max(nm,sum(v[2].nbytes for v in bb))
        one=old.indexed(aa[0],half[:,0])[0]&old.indexed(aa[1],half[:,1])[0]
        two=old.indexed(bb[0],rx[:,0])[0]&old.indexed(bb[1],rx[:,1])[0]
        mask_diffs+=np.count_nonzero(one!=two)
        for c,cell in enumerate(cells):
            qs=groups[cell]
            lo=y[qs].min(axis=0); hi=y[qs].max(axis=0)
            near=np.maximum(lo,np.minimum(hi,x))
            with np.errstate(over='ignore'):
                has=old.d2(x,near)<=r2
            a=np.flatnonzero(has&((one&(1<<c))!=0))
            b=np.flatnonzero(has&((two&(1<<c))!=0))
            assert np.array_equal(a,b)
            for q in qs:
                with np.errstate(over='ignore'):
                    okay=(old.d2(x,y[q])<=r2)
                if ign: okay[q]=False
                assert np.array_equal(b[okay[b]][:k],np.flatnonzero(okay)[:k])
                rows+=1
    return(rows,mask_diffs,am,nm)

def cloud(g,n,half=400): return (g.integers(-half,half+1,size=(n,2))*.5).astype(np.float32)
if __name__=='__main__':
    print('case,ordered_rows,raw_mask_diffs,old_max_axis_bytes,new_max_axis_bytes')
    cnt=0
    for r,half,seed in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:
        g=np.random.default_rng(seed)
        out=exercise(cloud(g,5700,half),cloud(g,256,half),r,64,40);cnt+=out[0]
        print(','.join(map(str,('cluster' if half==4 else r,*out))))
    # Dense grid of exact and one-ULP offset coordinates around positive/negative half ties.
    near=np.array([-40,-24,-8,-0.,0.,8,24,40],np.float32)
    near=np.stack([np.nextafter(near,np.float32(-np.inf)),near,np.nextafter(near,np.float32(np.inf))]).ravel()
    x=np.array([(a,b) for a in near for b in near],np.float32)
    y=x[[0,22,50,55,120,290,420,550]].copy()
    for ex in (-61,-20,0,20,60):
        out=exercise(np.ldexp(x,ex),np.ldexp(y,ex),np.ldexp(np.float32(6),ex),64,1,True);cnt+=out[0]
        print(','.join(map(str,(f'ties{ex}',*out))))
    edges=np.array([-np.inf,-100000,-3.5,-2.5,-1.5,-.5,.5,1.5,2.5,3.5,100000,np.inf],np.float32)
    assert sentinel_key(edges,-2,2).tolist()==[-3,-3,-3,-2,-2,0,0,2,2,3,3,3]
    print('total',cnt)
