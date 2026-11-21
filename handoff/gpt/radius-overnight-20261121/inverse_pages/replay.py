"""Exact CPU semantics and work counts for a bounded half-cell directory."""
import math
import numpy as np

NB=2048
SPAN_MAX=512
def pad(n): return (n+63)//64*64

def d2(x,y):
    d=np.subtract(x,y,dtype=np.float32)
    s=np.multiply(d,d,dtype=np.float32)
    return np.add(s[:,0],s[:,1],dtype=np.float32)

def axis(keys):
    lo=min(keys)*2-1
    hi=max(keys)*2+2
    if hi-lo+1>SPAN_MAX: return None
    vals=np.zeros(hi-lo+1,np.uint16)
    for c,k in enumerate(keys):
        a=2*k-1-lo
        vals[a:a+4] |= 1<<c
    return lo,hi,vals

def indexed(data,coords):
    lo,hi,vals=data
    yes=(lo<=coords)&(coords<=hi)
    masks=np.zeros(len(coords),np.uint16)
    masks[yes]=vals[coords[yes]-lo]
    return masks, int(yes.sum())

PAGE=64
PAGES=32

class Pages:
    def __init__(self,ng):
        # 32x64 uint32 entries, starting at 256-byte aligned offset on target.
        self.id=np.empty((PAGES,PAGE),np.uint32)
        self.next=np.full(PAGES,-1,np.int32)
        self.length=np.zeros(PAGES,np.uint32)
        self.head=[-1]*ng
        self.tail=[-1]*ng
        self.n=0
    def push(self,c,j):
        t=self.tail[c]
        if t<0 or self.length[t]==PAGE:
            if self.n==PAGES: return False
            z=self.n; self.n+=1
            if t<0: self.head[c]=z
            else: self.next[t]=z
            self.tail[c]=t=z
        self.id[t,self.length[t]]=j
        self.length[t]+=1
        return True
    def list(self,c):
        out=[]; t=self.head[c]
        while t>=0:
            out.extend(self.id[t,:self.length[t]])
            t=self.next[t]
        return np.asarray(out,dtype=np.int64)

def measure(x,y,r,k,owners,ign,screen=True):
    x=np.asarray(x,np.float32); y=np.asarray(y,np.float32)
    r=np.float32(r); r2=r*r
    want=[np.flatnonzero((d2(x,q)<=r2)&((np.arange(len(x)) != i) if ign else True))[:k].tolist()
          for i,q in enumerate(y)]
    valid=(np.isfinite(r2) and r2>=np.finfo(np.float32).tiny
           and r>0 and np.isfinite(x).all() and np.isfinite(y).all())
    if not valid: return [],len(want)
    # CPU binary64 values exactly represent the binary32 inputs; ldexp by a
    # power of two is exact here, with an explicit representable-key guard.
    e=math.floor(math.log2(float(r2))/2)
    while 2.**(2*e)<=float(r2): e+=1
    if not -126 <= 2*e <= 127: return [],len(want)
    # h=2**e, h² exactly representable and strictly above baseline r².
    # Both point/query use the identical signed floor of x/h.
    xn=np.ldexp(x.astype(np.float64),-e)
    yn=np.ldexp(y.astype(np.float64),-e)
    if max(abs(xn).max(),abs(yn).max())>2**20: return [],len(want)
    hc=np.floor(xn).astype('int64')
    yc=np.floor(yn).astype('int64')//2
    results=[]
    for ids in np.array_split(np.arange(len(y)),owners):
        assert len(ids)<=16
        grp={}
        for q in ids: grp.setdefault(tuple(yc[q]),[]).append(int(q))
        keys=list(grp)
        qs=[grp[key] for key in keys]
        lo=[y[a].min(axis=0) for a in qs];hi=[y[a].max(axis=0) for a in qs]
        a0=axis([int(key[0]) for key in keys])
        a1=axis([int(key[1]) for key in keys])
        if a0 is None or a1 is None:
            continue  # no partial output
        setup_bytes=2*(len(a0[2])+len(a1[2]))
        axis_reads=0
        out={int(q):[] for q in ids}
        box=allbox=dense=refine=lookups=arena=active_tiles=screened=overflows=0
        for j in range(0,len(x),NB):
            tile=x[j:j+NB]
            live=[[q for q in a if len(out[q])<k] for a in qs]
            if not any(live): break
            cand=[[] for _ in qs]
            h=hc[j:j+NB]
            pages=Pages(len(live))
            active_tiles+=1
            alive=sum(1<<c for c,rows in enumerate(live) if rows)
            # Pre-admission reads only dispersed sample keys; no full mask built.
            idx=np.arange(min(64,len(tile)))*len(tile)//min(64,len(tile))
            reject=False
            if screen:
                xx,nx=indexed(a0,h[idx,0]); yy,ny=indexed(a1,h[idx,1])
                lookups+=len(idx); axis_reads+=nx+ny
                pilot=xx&yy&np.uint16(alive)
                reject=sum(int(u).bit_count() for u in pilot)>len(idx)
            screened+=int(reject)
            if not reject:
                xs,nx=indexed(a0,h[:,0]); ys,ny=indexed(a1,h[:,1])
                axis_reads+=nx+ny; lookups+=len(h)
                mask=xs&ys&np.uint16(alive)
                lohs=[np.maximum(l,np.minimum(h,tile)) for l,h in zip(lo,hi)]
                for f in np.flatnonzero(mask):
                    m=int(mask[f])
                    assert m.bit_count()<=4
                    while m:
                        bit=m&-m
                        c=bit.bit_length()-1
                        box+=1
                        near=lohs[c][f:f+1]
                        if d2(tile[f:f+1],near)[0]<=r2 and not pages.push(c,f):
                            reject=True; overflows+=1; break
                        m^=bit
                    if reject: break
            arena=max(arena,pages.n)
            for c,active in enumerate(live):
                if not active: continue
                dense+=pad(len(tile))*len(active)
                allbox+=len(tile)
                if reject:
                    # Nothing emitted yet; use original dense tile with prior counts.
                    actual=np.arange(len(tile))
                else:
                    actual=pages.list(c)
                    exact_box=np.flatnonzero(d2(tile,lohs[c])<=r2)
                    assert np.array_equal(actual,exact_box)
                refine+=pad(len(actual))*len(active)
                for q in active:
                    points=j+actual
                    good=(d2(tile[actual],y[q])<=r2)&((points!=q) if ign else True)
                    out[q].extend(points[good][:(k-len(out[q]))].tolist())
        assert all(out[q]==want[q] for q in out)
        results.append((len(ids),lookups,setup_bytes,axis_reads,
                        box,allbox,dense,refine,4*PAGE*arena,active_tiles,screened,overflows))
    return results,len(want)-sum(s[0] for s in results)

def cloud(g,n,half): return (g.integers(-half,half+1,size=(n,2))*.5).astype(np.float32)

if __name__=='__main__':
    print('case,rows,fallback,owner,lookups,axis_bytes,axis_reads,box_tests,old_box_tests,dense_padded,refine_padded,peak_arena_B,active_tiles,screened_tiles,overflow_tiles')
    total=0
    def run(name,x,y,r,k,owners,ign=False,screen=True):
        global total
        stats,fb=measure(x,y,r,k,owners,ign,screen)
        assert stats and fb==0,(name,fb)
        for i,z in enumerate(stats): print(','.join(map(str,(name,len(y),fb,i,*z[1:]))))
        total+=sum(s[0] for s in stats)
    for r,half,seed in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:
        g=np.random.default_rng(seed);x=cloud(g,5700,half);y=cloud(g,256,half)
        run('cluster' if half==4 else str(r),x,y,r,64,40)
        if half==4: run('cluster_no_screen',x,y,r,64,40,screen=False)
    # Guard bands around both signs, exact boundaries and K spanning an X tile.
    x=np.zeros((4097,2),np.float32); x[:,0]=64
    x[:4,0]=[-2.,-1.,0.,1.]; x[2048:2114,0]=-1.; x[-1,0]=1.
    y=np.zeros((16,2),np.float32)
    y[:,0]=np.resize([np.nextafter(np.float32(-2),np.float32(-1)),-2.,-1.,
                      np.nextafter(np.float32(-1),np.float32(0)),0.,1.,2.],16)
    run('boundary',x,y,1.,64,1,True)
    run('translated',x+2**20,y+2**20,1.,64,1,True)
    assert measure(x,y,2.**-80,64,1,True)==([],len(y))
    assert measure(x+2**24,y+2**24,1.,64,1,True)==([],len(y))
    print('verified_ordered_rows',total)
