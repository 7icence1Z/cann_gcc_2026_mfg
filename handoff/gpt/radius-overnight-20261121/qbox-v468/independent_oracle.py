#!/usr/bin/env python3
"""Independent CPU semantics witness, not the kernel, target ABI, or timing."""
import numpy as np
np.seterr(over="ignore", invalid="ignore", under="ignore")


def d2(x, q):
    a = np.subtract(x[:,0], q[0], dtype=np.float32)
    b = np.subtract(x[:,1], q[1], dtype=np.float32)
    return np.add(a*a,b*b,dtype=np.float32)


def baseline(x,y,k,r2,ignore,order):
    out=np.full((2,len(y),k),-1,np.int64)
    for q in order:
        js=np.flatnonzero(d2(x,y[q]) <= r2)
        if ignore: js=js[js!=q]
        js=js[:k]
        out[0,q,:len(js)]=q
        out[1,q,:len(js)]=js
    return out


def grouped(x,y,k,r2,ignore,order,bins,nb,cap):
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(r2) and r2>0):
        return baseline(x,y,k,r2,ignore,order), (0,0,0,1)
    # Deliberately independent grouping; FP64 geometry selects bins only.
    lo=y.min(0).astype(np.float64); hi=y.max(0).astype(np.float64)
    scale=np.where(hi>lo,hi-lo,1.)
    codes=np.minimum(bins-1,((y.astype(np.float64)-lo)/scale*bins).astype(np.int32))
    groups={}
    for q in order: groups.setdefault(tuple(codes[q]), []).append(q)
    cnt=np.zeros(len(y),np.int64)
    out=np.full((2,len(y),k),-1,np.int64)
    comp=sat=empty=0
    for first in range(0,len(x),nb):
        if np.all(cnt==k):break
        tile=x[first:first+nb]
        for g in groups.values():
            live=[q for q in g if cnt[q]<k]
            if not live:continue
            lower=y[g].min(0); upper=y[g].max(0)
            # Same-orientation endpoint residual as baseline. Inside zero.
            dl=tile-lower; du=tile-upper
            minimum=np.where(tile<lower,dl,np.where(tile>upper,du,np.float32(0)))
            term=minimum*minimum
            bound=term[:,0]+term[:,1]
            cand=np.flatnonzero(~(bound>r2))
            # Check enclosure independently even for pairs that a prior tile retired.
            for q in live:
                truth=d2(tile,y[q])<=r2
                assert not np.any(truth & (bound>r2)), (first,q,lower,upper)
            if len(cand)>cap:
                sat+=1
                cand=np.arange(len(tile))  # no output modified before tile fallback
            elif len(cand):comp+=1
            else:empty+=1
            xp=tile[cand]
            for q in live:
                js=cand[d2(xp,y[q])<=r2]+first
                if ignore:js=js[js!=q]
                js=js[:k-cnt[q]]
                out[0,q,cnt[q]:cnt[q]+len(js)]=q
                out[1,q,cnt[q]:cnt[q]+len(js)]=js
                cnt[q]+=len(js)
    return out,(comp,sat,empty,0)


def tests():
    rng=np.random.default_rng(468)
    ff=np.finfo(np.float32)
    rounds=0; qc=0; visits=np.zeros(4,np.int64)
    for case in range(52):
        n=[1,31,32,63,64,65,127,128,129,255,256,257,2047,2048,2049,4097][case%16]
        m=[1,5,17,30,65][case%5]; kind=case%8
        x=rng.uniform(-2,2,(n,2)).astype(np.float32)
        y=rng.uniform(-2,2,(m,2)).astype(np.float32)
        r2=np.float32(.0625)
        if kind==0: y[::2]=[0,0]; x[::3]=[0,0]
        if kind==1: x[:]=[10,10]; y[::2]=[0,0]  # all pad
        if kind==2: x[:]=[0,0]; y[:]=[0,0]      # saturation, self and first K
        if kind==3:
            y[:]=[0,0]
            x[:,0]=np.resize(np.array([-.25,.25,np.nextafter(np.float32(.25),0,dtype=np.float32),
                                        np.nextafter(np.float32(.25),1,dtype=np.float32)],np.float32),n)
            x[:,1]=0
        if kind==4:
            x[0]=[-ff.max,ff.max]; y[::2]=[ff.max,-ff.max]
        if kind==5:
            x[-1,0]=np.nan if case%3 else np.inf
        if kind==6:
            y[-1,1]=-np.inf if case%3 else np.nan
        if kind==7:
            r2=[np.float32(0),np.float32(np.inf),np.float32(np.nan)][case%3]
        order=rng.permutation(m)
        for ignore in (False,True):
            for k in (1,4,32,64,129):
                ref=baseline(x,y,k,r2,ignore,np.arange(m))
                for bins in (2,4):
                    for nb,cap in ((64,16),(256,128),(2048,128)):
                        got, v=grouped(x,y,k,r2,ignore,order,bins,nb,cap)
                        assert got.tobytes()==ref.tobytes(),(case,ignore,k,bins,nb)
                        visits+=v
                        rounds+=1; qc+=m
    # Same group skips empty first tile, then exercises explicitly 128/129 cap.
    for width in (128,129):
        x=np.ones((2048+width,2),np.float32)*10
        x[2048:]=0; y=np.zeros((7,2),np.float32); order=np.arange(6,-1,-1)
        for bins in (2,4):
            ref=baseline(x,y,129,np.float32(.01),True,order)
            got,v=grouped(x,y,129,np.float32(.01),True,order,bins,2048,128)
            assert np.array_equal(got,ref)
            assert v == ((1,0,1,0) if width==128 else (0,1,1,0)), v
            visits+=v; rounds+=1; qc+=len(y)
    print(f"{rounds} two-row byte comparisons / {qc} queries; comp/saturation/empty/nonfinite-or-r2-fallback={visits.tolist()}")


if __name__=='__main__':tests()
