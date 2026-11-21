"""CPU only: choose bin geometry; exactness comes from assigned-point extrema."""
from functools import partial
import math
import numpy as np
from prototype import slab, run, oracle

def direct_axis(L,U,y,r2,c):
    out=[0]*len(L)
    for b in np.flatnonzero(L<=U):
        d=np.maximum(np.maximum(L[b]-y,y-U[b]),np.float32(0))
        out[b]=sum(1<<j for j in np.flatnonzero(d*d<=r2).tolist())
        c["axis_box_tests"]+=len(y)
    return out

def numeric(x, yy, r2, B, c, robust, axis_builder=direct_axis):
    assert B == 32
    xx = x.astype(np.float32)
    lo, hi = xx.min(axis=0), xx.max(axis=0)
    if robust:
        # 9 fixed positions, not data-dependent retry. Width = ceil_pow2(r)/2.
        sample = xx[np.linspace(0, len(xx)-1, 9, dtype=int)]
        center = np.sort(sample, axis=0)[4].astype(np.float64)
        width = math.ldexp(1., math.ceil(math.log2(math.sqrt(float(r2))))-1)
        # Interior bins 1..30; independent lower and upper overflow bins.
        origin = center-15*width
        position = (xx-origin)/width+1
        c["sample"] += 18
    else:
        # Power-of-two, full-span, computed without a division by zero.
        width = np.array([2.**math.ceil(math.log2(max(float(h-l)/31,2.**-24)))
                          for l,h in zip(lo,hi)])
        position = (xx.astype(np.float64)-lo)/width
    # Clip before narrowing. Truncation and floor coincide after clipping.
    idx = np.clip(position,0,B-1).astype(np.int32)
    c["rank_records"] += len(x)
    c["axis_comps"] += 2*len(x)
    c["numeric_extra"] += 6*len(x)
    masks = []
    for a in range(2):
        L=np.full(B,np.inf,dtype=np.float32)
        U=np.full(B,-np.inf,dtype=np.float32)
        np.minimum.at(L,idx[:,a],xx[:,a])
        np.maximum.at(U,idx[:,a],xx[:,a])
        masks.append(axis_builder(L,U,yy[:,a],r2,c))
    return idx,masks

def potential(c):
    # Illustrative only. Both numeric arms are charged the same incremental
    # bin encoding + extrema work; robust also charged 8 work units per sample.
    return (c["padded_lanes"]+4*c["point_probes"]+2*c["rank_records"]+
            2*c["candidate_events"]+c["axis_comps"]+3*c["axis_box_tests"]+
            c["numeric_extra"]+8*c["sample"])

def fixture(kind,n,m,k,w):
    g=np.random.default_rng(921533+n+m)
    x=g.uniform(-1,1,(n,2)).astype(np.float16)
    y=g.uniform(-1,1,(m,2)).astype(np.float16)
    r={"sparse":.018,"mid":.085,"broad":.24,"dense":2.9,"late":.035,
       "mixed":.065,"out+":.085,"out+-":.085,"sample-out":.085,"bimodal":.085,
       "translated":.085,"boundary":.0625,"zero":0.,"nan":.085}[kind]
    if kind=="late": x[:min(n,2048)] = 4
    if kind=="mixed":
        x[:min(n,130)] = .25
        y[::4] = .25
    if kind=="out+": x[1] = 512
    if kind=="out+-": x[1] = 512; x[-2] = -512
    if kind=="sample-out": x[0] = -512; x[127] = 512; x[255] = 512
    if kind=="bimodal":
        x[::2]+=4; y[::2]+=4
    if kind=="translated":
        x+=1024;y+=1024
    if kind=="boundary":
        x[:3]=[[.0625,0],[0,-.0625],[.0625,2**-24]];y[:3]=0
    if kind=="nan": x[63,0]=np.nan;y[0,0]=np.inf
    if n>129 and kind not in ("nan","late","boundary"):
        y[0]=x[64];y[1]=x[128]
    test=oracle(x,y,k,r,True)
    vals=[]
    for b in range(0,m,w):
        arms=[run(x,y[b:b+w],b,k,r,True,False)]
        for builder in (slab,partial(numeric,robust=False),partial(numeric,robust=True)):
            arms.append(run(x,y[b:b+w],b,k,r,True,True,cap=128,build=builder))
        assert all(np.array_equal(out,test[:,b:b+w]) for out,c in arms), (kind,n,b)
        vals.append([c for out,c in arms])
    peak=max(a[0]["padded_lanes"] for a in vals)
    return [tuple(max(f(a[i]) for a in vals) for f in
                  (lambda c:c["padded_lanes"],potential,lambda c:c["fallback_queries"]))
            for i in range(4)]

def main():
    print("Geometry only. Each arm: peak padded lanes / illustrative owner cost ratio / peak dense-fallback tiles.")
    count=0
    for n,m,k,w in ((2049,125,64,32),(5800,240,64,30),(8193,128,32,64)):
        for kind in ("sparse","mid","broad","dense","late","mixed","out+","out+-",
                     "sample-out","bimodal","translated","boundary","zero","nan"):
            a=fixture(kind,n,m,k,w); count+=1
            base=a[0][0]
            print(n,m,k,w,kind,base,*[f"{l}/{p/base:.3f}/{f}" for l,p,f in a[1:]])
    print(f"PASS {count} fixtures; 4 arms exact vs oracle, both output rows")
if __name__=="__main__":
    main()
