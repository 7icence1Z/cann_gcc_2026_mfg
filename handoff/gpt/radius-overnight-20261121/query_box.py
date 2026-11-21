"""CPU exact Radius with owner-local query boxes. Finite, single batch only.
Only queries are grouped; reference point order and output ownership are fixed.
The winning outer-only variant stably packs each tile's candidate x and global
j ONCE per group. Each query uses the original FP32 test over that ordered
subset, so it needs neither per-query sort nor scattered mask restoration.
RN subtraction and squares give an outward interval; monotone accumulation
in the original order preserves the lower bound. Exceptional FP input or
unsupported layout would take the original route, not this model.
Counts bound and padded exact lanes, not speed. A bound lane is NOT the same
cost as a dense lane; charge grouping, multi-plane compaction, fences, and full
output. Candidate stops if measured full path is not faster or own-Q too small.
"""
import numpy as np
N=8193
NB=2048
OWN=512
R=0.065
K=64

def sumd(t):
    s=t[...,0]+t[...,1]
    if t.shape[-1]==3:s=s+t[...,2]
    return s

def all_dist(x,y):
    dz=x[None,:,:]-y[:,None,:]
    return sumd(dz*dz)

def indices(y,width,begin,end):
    q=np.floor(y[begin:end]/width).astype(np.int64)
    groups={}
    for i,j in enumerate(q,begin):
        groups.setdefault(tuple(j),[]).append(i)
    for g in groups.values():
        for part in range(0,len(g),64):yield np.asarray(g[part:part+64])

def oracle(x,y,r2,pad=False):
    out=np.full((2,len(y),K),-1,dtype=np.int64)
    visits=0
    for qi in range(0,len(y),64):
        b=all_dist(x,y[qi:qi+64])
        for ii, row in enumerate(b,qi):
            ok=np.flatnonzero(row<=r2); ok=ok[ok!=ii][:K]
            out[0,ii,:len(ok)]=ii;out[1,ii,:len(ok)]=ok
            visit=min(len(x), ((int(ok[-1])//NB)+1)*NB) if len(ok)==K else len(x)
            visits+=((visit+63)//64)*64 if pad else visit
    return out, visits

def work(x,y,r2,width,lower_only=False,grouper=indices,min_live=4,budget=None):
    out=np.full((2,len(y),K),-1,dtype=np.int64)
    got=np.zeros(len(y),np.int32)
    bcount=ecount=aligned=0
    ng=0; covered=0; probes=0
    loads=0
    for begin in range(0,len(y),OWN):
        end=min(len(y),begin+OWN)
        groups=list(grouper(y,width,begin,end))
        boxes=[(q,y[q].min(axis=0),y[q].max(axis=0)) for q in groups]
        cooled=np.zeros(len(boxes),dtype=bool)
        ng+=len(groups)
        covered+=sum(len(q) for q in groups if len(q)>=4)
        for j in range(0,len(x),NB):
            if np.all(got[begin:end]==K):break
            xp=x[j:j+NB]  # stage/deinterleave X once, shared across the owner's groups
            loads+=1
            for gi,(q,l,u) in enumerate(boxes):
                live=q[got[q]<K]
                if not len(live):continue
                if budget is not None:
                    budget["eligible_live"][min(len(live),64)]+=1
                liable=len(live)>=min_live and not cooled[gi]
                if not liable:
                    sure=np.zeros(len(xp),dtype=bool)
                    cand=np.arange(len(xp))
                else:
                    a=xp-u;b=xp-l;aa=a*a;bb=b*b
                    lo=sumd(np.where((a<=0)&(b>=0),0,np.minimum(aa,bb)))
                    sure=np.zeros(len(xp),dtype=bool) if lower_only else sumd(np.maximum(aa,bb))<=r2
                    cand=np.flatnonzero((~sure)&~(lo>r2))
                    probes+=len(xp)
                    xp_pad=((len(xp)+63)//64)*64
                    bcount+=(1 if lower_only else 2)*xp_pad
                    if budget is not None:
                        cp=((len(cand)+63)//64)*64
                        # A counted bad tile has already paid the bound and
                        # count-only index compaction. Skip the remaining packs.
                        # Cool until the next owner group; semantic no-op.
                        ncols=x.shape[1]+1
                        if cp*2>xp_pad or 3*xp_pad+len(live)*cp>len(live)*xp_pad:
                            ncols=1
                            budget["overpriced"]+=1
                            cooled[gi]=True
                        budget["pack_B"]+=ncols*4*(len(xp)+len(cand))+(ncols+1)*xp_pad//8
                        budget["pack_events"]+=ncols
                        if cooled[gi]:
                            cand=np.arange(len(xp))
                            sure=np.zeros(len(xp),dtype=bool)
                ecount+=len(cand)*len(live);aligned+=((len(cand)+63)//64)*64*len(live)
                exact=(all_dist(xp[cand],y[live])<=r2)
                for i,mask in zip(live,exact,strict=True):
                    hits=sure.copy();hits[cand[mask]]=True
                    si=int(i)-j
                    if 0<=si<len(xp):hits[si]=False
                    emit(i,j,np.flatnonzero(hits),out,got)
    # Same X tile count as ordinary owner-wide scan with identical first-K retirement.
    expected=sum((min(len(x), max(int(out[1,i,-1])+1 if got[i]==K else len(x)
                                  for i in range(begin,min(begin+OWN,len(y)))))+NB-1)//NB
                 for begin in range(0,len(y),OWN))
    assert expected==loads,(expected,loads)
    return out,(ng,covered,bcount,ecount,aligned,probes)

def emit(i,j,h,out,got):
    h=h[:K-got[i]]
    sl=slice(got[i],got[i]+len(h))
    out[0,i,sl]=i;out[1,i,sl]=j+h
    got[i]+=len(h)

def main():
    rng=np.random.default_rng(5151);nqueries=count=0
    for d in (2,3):
        x=rng.uniform(0,1,(N,d)).astype(np.float32)
        cent=rng.uniform(.13,.87,(12,d)).astype(np.float32)
        for label,y in [('uniform',rng.uniform(0,1,(1024,d)).astype(np.float32)),
                        ('clusters',np.clip(cent[rng.integers(0,len(cent),1024)]
                                  + rng.normal(0,.002,(1024,d)),0,1).astype(np.float32))]:
            r2=np.float32(R)*np.float32(R)
            ref,base=oracle(x,y,r2)
            for f,lower in [(f,False) for f in (.25,.5,1,2,3,4,6)] + [(f,True) for f in (1,2,3,4,6)]:
                z,(ng,cv,b,e,a,p)=work(x,y,r2,R*f,lower)
                assert z.tobytes()==ref.tobytes()
                print(f"D{d} {label:8s} {'outer' if lower else 'dual ':5s} width={f:.2g}r base={base:,} groups={ng} coverage={cv/len(y):.1%} "
                      f"bounds={b/base:.3f} exact={e/base:.3f} padded={a/base:.3f} subtotal={(b+a)/base:.3f}")
                nqueries+=len(y); count+=1
    print(f"{count} variants, {nqueries} queries, both rows exact; not device speed")

def owner_sweep():
    global OWN
    g=np.random.default_rng(5151)
    for d,f in ((2,4),(3,6)):
        x=g.uniform(0,1,(N,d)).astype(np.float32)
        y=g.uniform(0,1,(1024,d)).astype(np.float32)
        r2=np.float32(R)*np.float32(R)
        ref,base=oracle(x,y,r2)
        for OWN in (32,64,128,512):
            out,(_,cv,b,_,a,_)=work(x,y,r2,R*f,True)
            assert out.tobytes()==ref.tobytes()
            print(f"D{d} own={OWN} coverage={cv/len(y):.1%} "
                  f"subtotal charging 2.5x per shared bound lane={(2.5*b+a)/base:.3f} (assumed)")
if __name__=="__main__":
    main()
    owner_sweep()
