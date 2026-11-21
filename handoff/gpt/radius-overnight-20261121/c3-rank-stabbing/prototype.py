"""CPU only: stab *queries* in original X order using finite binary16 rank slabs."""
import numpy as np
from collections import defaultdict

def rank(x):
    u=x.astype(np.float16,copy=False).view(np.uint16).astype(np.int32)
    return np.where(u&0x8000,65535-u,u+32768)

def unrank(r):
    return np.where(r<32768,65535-r,r-32768).astype(np.uint16).view(np.float16).astype(np.float32)

def slab(x, yy, r2, B, c):
    rr=rank(x)
    lo,hi=rr.min(axis=0),rr.max(axis=0)
    s=np.maximum(hi-lo+1,1)
    shift=np.asarray([max(0,((int(v)+B-1)//B - 1).bit_length()) for v in s],dtype=np.int32)
    idx=(rr-lo)>>shift
    assert np.all(idx>=0) and np.all(idx<B)
    c["rank_records"]+=len(x)
    c["axis_comps"]+=2*len(x)
    masks=[]
    for a in range(2):
        slots=int(idx[:,a].max())+1
        left=lo[a]+(np.arange(slots,dtype=np.int32)<<shift[a])
        right=np.minimum(left+(1<<shift[a])-1,hi[a])
        L,U=unrank(left),unrank(right)
        out=[]
        for l,u in zip(L,U):
            a0=l-yy[:,a]; a1=u-yy[:,a]
            d=np.maximum(np.maximum(a0,-a1),np.float32(0))
            admissible=(d*d<=r2)
            out.append(sum(1<<j for j in np.flatnonzero(admissible).tolist()))
        c["axis_box_tests"]+=len(yy)*len(out)
        masks.append(out)
    return idx,masks

def d2(x,q):
    d=x.astype(np.float32)-q
    s=d*d
    return s[...,0]+s[...,1]

def pd(n):
    return ((n+63)//64)*64

def point_emit(slots,masks,nq,cap,c):
    live=(1<<nq)-1
    pulled=[[] for _ in range(nq)]
    overflowing=set()
    for p in range(len(slots)):
        if not live: break
        c["point_probes"]+=1
        hitmask=masks[0][slots[p,0]] & masks[1][slots[p,1]] & live
        while hitmask:
            bit=hitmask&-hitmask
            gi=bit.bit_length()-1
            c["candidate_events"]+=1
            if len(pulled[gi])>=cap:
                overflowing.add(gi)
                live^=bit
            else:
                pulled[gi].append(p)
            hitmask^=bit
    return pulled,overflowing

def run(x,y,qbase,k,r,ignore,fast,cap=0,interaction=256,build=slab,emit=point_emit):
    """Single owner stripe, single batch. Point visit is always increasing original j."""
    r2=np.float32(r)*np.float32(r)
    y32=y.astype(np.float32)
    hits=[[] for _ in y]
    c=defaultdict(int)
    for st in range(0,len(x),2048):
        alive=[i for i,h in enumerate(hits) if len(h)<k]
        if not alive:
            break
        xx=x[st:st+2048]
        flag = (fast and 1<=len(alive)<=64 and np.isfinite(r2) and
                r2>=np.finfo(np.float32).tiny and np.all(np.isfinite(y32[alive])) and
                np.all(np.isfinite(xx)))
        if not flag:
            for i in alive:
                h=np.flatnonzero(d2(xx,y32[i])<=r2)
                c["padded_lanes"]+=pd(len(xx))
                c["exact_pairs"]+=len(xx)
                for j in h:
                    gj=int(j)+st
                    if not ignore or gj!=qbase+i:
                        hits[i].append(gj)
                        if len(hits[i])==k: break
            continue
        slots, masks=build(xx,y32[alive],r2,32,c)
        live=(1<<len(alive))-1
        if cap:
            # One bounded original-order list per candidate query, no output
            # before admission. Overflow consumes none of the provisional list.
            pulled,overflowing=emit(slots,masks,len(alive),cap,c)
            c["fallback_queries"]+=len(overflowing)
            for gi,js in enumerate(pulled):
                ix=np.arange(len(xx)) if gi in overflowing else np.asarray(js,dtype=np.int32)
                if not len(ix): continue
                i=alive[gi]
                c["padded_lanes"]+=pd(len(ix))
                c["exact_pairs"]+=len(ix)
                for j in ix[d2(xx[ix],y32[i])<=r2]:
                    gj=int(j)+st
                    if not ignore or gj!=qbase+i:
                        hits[i].append(gj)
                        if len(hits[i])==k: break
            continue
        for start in range(0,len(xx),interaction):
            pulled=[[] for _ in alive]
            for p in range(start,min(start+interaction,len(xx))):
                if not live: break
                c["point_probes"]+=1
                hitmask=masks[0][slots[p,0]] & masks[1][slots[p,1]] & live
                while hitmask:
                    bit=hitmask&-hitmask
                    gi=bit.bit_length()-1
                    pulled[gi].append(p)
                    c["candidate_events"]+=1
                    hitmask^=bit
            for gi,js in enumerate(pulled):
                if not js: continue
                i=alive[gi]
                c["padded_lanes"]+=pd(len(js))
                c["exact_pairs"]+=len(js)
                ix=np.asarray(js)
                got=ix[d2(xx[ix],y32[i])<=r2]
                for j in got:
                    gj=int(j)+st
                    if not ignore or gj!=qbase+i:
                        hits[i].append(gj)
                        if len(hits[i])==k:
                            live^=1<<gi
                            break
            if not live: break
    out=np.full((2,len(y),k),-1,dtype=np.int64)
    for i,h in enumerate(hits):
        out[0,i,:len(h)]=qbase+i;out[1,i,:len(h)]=h
    return out,c

def oracle(x,y,k,r,ignore):
    r2=np.float32(r)*np.float32(r)
    out=np.full((2,len(y),k),-1,dtype=np.int64)
    jj=np.arange(len(x))
    for i, q in enumerate(y):
        dx=x[:,0].astype(np.float32)-np.float32(q[0])
        dy=x[:,1].astype(np.float32)-np.float32(q[1])
        h=jj[(dx*dx+dy*dy<=r2)&((jj!=i) if ignore else True)][:k]
        out[0,i,:len(h)]=i;out[1,i,:len(h)]=h
    return out

def stats(kind,N,M,k,W):
    g=np.random.default_rng(921533+N+int(M))
    x=g.uniform(-1,1,(N,2)).astype(np.float16)
    y=g.uniform(-1,1,(M,2)).astype(np.float16)
    r={"sparse":.018,"mid":.085,"uniform":.24,"dense":2.9,"repeat":.1,"nan":.06,"zero":0.,"late":.035,"overflow":.065}[kind]
    if kind=="repeat": x[::32]=y[0];y[1::8]=y[0]
    if kind=="nan": x[63,0]=np.nan;y[0,0]=np.inf
    if kind=="late": x[:min(2048,N)] = np.float16(4)
    if kind=="overflow":
        x[:min(130,N)]=np.float16(.25)
        y[::4]=np.float16(.25)
    if N>129 and kind not in ("nan","late"):
        y[0]=x[64];y[1]=x[128]
    exp=oracle(x,y,k,r,True)
    ratios=[]
    for b in range(0,len(y),W):
        yy=y[b:b+W]
        A,ca=run(x,yy,b,k,r,True,False)
        B,cb=run(x,yy,b,k,r,True,True)
        C,cc=run(x,yy,b,k,r,True,True,cap=64)
        D,cd=run(x,yy,b,k,r,True,True,cap=128)
        assert all(np.array_equal(A,t) for t in (B,C,D,exp[:,b:b+W]))
        ratios.append((ca,cb,cc,cd))
    p0=max(q[0]["padded_lanes"] for q in ratios)
    # Per-owner illustrative charges, before max. Not device prices.
    def weighted(b):
        return (b["padded_lanes"]+4*b["point_probes"]+2*b["rank_records"]+
                2*b["candidate_events"]+b["axis_comps"]+3*b["axis_box_tests"])
    return (p0,*((max(q[i]["padded_lanes"] for q in ratios),
                  max(weighted(q[i]) for q in ratios),
                  max(q[i]["fallback_queries"] for q in ratios)) for i in (1,2,3)))

def main():
    print("fixture N M K owner old_lanes tuple=(padded_exact_lanes, illustrative_total, max_fallback_queries) for stripes256/cap64/cap128")
    for n,m,k,w in ((129,41,7,16),(2047,125,64,32),(2048,93,64,30),(2049,125,64,32),(5800,240,64,30),(8193,128,32,64)):
        for kind in ("sparse","mid","uniform","dense","repeat","nan","zero","late","overflow"):
            result=stats(kind,n,m,k,w)
            print(kind,n,m,k,w,*result)
    print("PASS 54 fixtures, all complete two rows byte-equal")
if __name__=="__main__":
    main()
