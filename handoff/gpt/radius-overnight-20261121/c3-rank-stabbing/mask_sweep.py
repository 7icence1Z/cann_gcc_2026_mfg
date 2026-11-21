"""CPU arm: exact query interval endpoints and XOR differences over occupied bins."""
import numpy as np
from functools import partial
from collections import defaultdict
from prototype import run,oracle
from numeric_bins import numeric,direct_axis,potential
from word_emit import build_fixture

def sweep_axis(L,U,y,r2,c):
    ii=np.flatnonzero(L<=U)
    b=len(ii)
    if b<12 or len(y)<4:
        return direct_axis(L,U,y,r2,c)
    low,high=L[ii],U[ii]
    c["mask_checks"]+=2*(b-1)
    if np.any(low[1:]<low[:-1]) or np.any(high[1:]<high[:-1]):
        return direct_axis(L,U,y,r2,c)
    marks=[0]*(b+1)
    c["mask_init"]+=b+1
    def first(pred):
        lo,hi=0,b
        while lo<hi:
            m=(lo+hi)//2
            c["mask_decisions"]+=1
            if pred(m):hi=m
            else:lo=m+1
        return lo
    for j,q in enumerate(y):
        def left(i):
            d=high[i]-q
            return d>=0 or d*d<=r2
        def right(i):
            d=low[i]-q
            return d>0 and d*d>r2
        a,z=first(left),first(right)
        if a<z:
            t=1<<j; marks[a]^=t; marks[z]^=t
            c["mask_marks"]+=2
    out=[0]*len(L);v=0
    for k,i in enumerate(ii):
        v^=marks[k];out[i]=v
    c["mask_xor"]+=b
    return out

def charge(c):
    return (3*c["mask_decisions"] + c["mask_checks"] + c["mask_init"] +
            c["mask_marks"] + c["mask_xor"])

def test_axes():
    rng=np.random.default_rng(5239273)
    n=0
    for N in range(1,33):
        for Q in (1,4,7,30,64):
            for rep in range(12):
                z=np.sort(rng.uniform(-2e3,2e3,2*N).astype(np.float32))
                l,u=z[::2].copy(),z[1::2].copy()
                y=rng.uniform(-2200,2200,Q).astype(np.float32)
                if rep%4==0:
                    l=l*0;u=u*0
                if rep%4==1:
                    l[::7]=np.inf;u[::7]=-np.inf
                if rep%4==2:
                    l=l[::-1];u=u[::-1]
                d=np.float32(l[-1]-y[-1]);r2=d*d
                if not np.isfinite(r2):r2=np.float32(1)
                if rep%3==1:r2=np.nextafter(r2,np.float32(0))
                if rep%3==2:r2=np.nextafter(r2,np.float32(np.inf))
                assert sweep_axis(l,u,y,r2,defaultdict(int))==direct_axis(l,u,y,r2,defaultdict(int))
                n+=1
    return n

def replay(n,m,w,kind,robust):
    x,y,r=build_fixture(kind,n,m)
    exp=oracle(x,y,64,r,True)
    peak=[0,0]
    tests=[0,0]
    for b in range(0,m,w):
        aa=[]
        for s,axis in enumerate((direct_axis,sweep_axis)):
            out,c=run(x,y[b:b+w],b,64,r,True,True,cap=128,
                      build=partial(numeric,robust=robust,axis_builder=axis))
            assert np.array_equal(out,exp[:,b:b+w]),(n,kind,b,s)
            peak[s]=max(peak[s],potential(c)+charge(c))
            tests[s]=max(tests[s],c["axis_box_tests"]+c["mask_decisions"])
            aa.append(c)
        for key in ("candidate_events","exact_pairs","padded_lanes","fallback_queries"):
            assert aa[0][key]==aa[1][key]
    return *tests,*peak

if __name__=='__main__':
    print(f'PASS {test_axes()} axis tables incl. gaps/unsorted, signed zero and adjacent FP32 thresholds')
    print('N M Q kind clipped direct_decisions sweep_decisions direct_peak sweep_peak')
    count=0
    for n,m,w in ((2049,125,32),(5800,240,30),(8193,128,64)):
        for typ in ('sparse','mid','outliers','diagonal','dense','broad','late','mixed'):
            for robust in (False,True):
                print(n,m,w,typ,int(robust),*replay(n,m,w,typ,robust));count+=1
    print(f'PASS {count} replay pairs; two output rows exact and same candidate/fallback/lane counts per owner')
