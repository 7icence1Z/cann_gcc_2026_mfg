"""Exact CPU semantics and work counts for a bounded half-cell directory."""
import math
import numpy as np

NB=2048
MASK=(1 << 64)-1
SLOTS=512
PROBES=8

def pad(n): return (n+63)//64*64

def d2(x,y):
    d=np.subtract(x,y,dtype=np.float32)
    s=np.multiply(d,d,dtype=np.float32)
    return np.add(s[:,0],s[:,1],dtype=np.float32)

def hid(x,y):
    # Checked signed half-keys are in [-2**21-1, 2**21+2].
    assert -2**22 <= x < 2**22 and -2**22 <= y < 2**22
    return ((x+(1<<22)) << 23) | (y+(1<<22))

class Directory:
    def __init__(self):
        self.key=[-1]*SLOTS
        self.value=[[] for _ in self.key]
        self.probes=0
        self.max_probe=0
    def slot(self,key):
        z=key
        for shift,salt in [(30,0xbf58476d1ce4e5b9),(27,0x94d049bb133111eb)]:
            z=((z^(z>>shift))*salt)&MASK
        start=(z^(z>>31))&(SLOTS-1)
        for p in range(PROBES):
            j=(start+p)&(SLOTS-1)
            self.probes+=1
            self.max_probe=max(self.max_probe,p+1)
            if self.key[j] in (-1,key): return j
        return None
    def add(self,key,v):
        j=self.slot(key)
        if j is None: return False
        self.key[j]=key
        self.value[j].append(v)
        assert len(self.value[j])<=4
        return True
    def get(self,key):
        j=self.slot(key)
        # With no deletion and bounded successful insertions, a miss after
        # PROBES inspections cannot be a member. No need for an unbounded loop.
        return [] if j is None or self.key[j]!=key else self.value[j]

def measure(x,y,r,k,owners,ign):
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
        directory=Directory(); inserted=True
        for c,(u,v) in enumerate(keys):
            for a in range(2*u-1,2*u+3):
                for b in range(2*v-1,2*v+3):
                    inserted &= directory.add(hid(int(a),int(b)),c)
        if not inserted:
            # Whole owner fallback before modifying any output.
            continue
        build_probe=directory.probes
        out={int(q):[] for q in ids}
        box=allbox=dense=refine=lookups=arena=0
        for j in range(0,len(x),NB):
            tile=x[j:j+NB]
            live=[[q for q in a if len(out[q])<k] for a in qs]
            if not any(live): break
            cand=[[] for _ in qs]
            for f,(hx,hy) in enumerate(hc[j:j+NB]):
                members=directory.get(hid(int(hx),int(hy)))
                lookups+=1
                for c in members:
                    if live[c]: cand[c].append(f)
            cur=0
            for c,active in enumerate(live):
                if not active: continue
                near=np.maximum(lo[c],np.minimum(hi[c],tile))
                exact_box=np.flatnonzero(d2(tile,near)<=r2)
                nearlist=np.asarray(cand[c],dtype='int64')
                box+=len(nearlist)
                actual=nearlist[d2(tile[nearlist],near[nearlist])<=r2]
                assert np.array_equal(actual,exact_box)
                allbox+=len(tile)
                cur+=pad(len(actual))
                dense+=pad(len(tile))*len(active)
                refine+=pad(len(actual))*len(active)
                for q in active:
                    points=j+actual
                    good=(d2(tile[actual],y[q])<=r2)&((points!=q) if ign else True)
                    out[q].extend(points[good][:(k-len(out[q]))].tolist())
            arena=max(arena,cur)
        assert all(out[q]==want[q] for q in out)
        results.append((len(ids),lookups,build_probe,directory.probes-build_probe,
                        box,allbox,dense,refine,4*arena,directory.max_probe))
    return results,len(want)-sum(s[0] for s in results)

def cloud(g,n,half): return (g.integers(-half,half+1,size=(n,2))*.5).astype(np.float32)

if __name__=='__main__':
    print('case,rows,fallback,owner,lookups,build_probes,lookup_probes,box_tests,old_box_tests,dense_padded,refine_padded,peak_arena_B,max_probe')
    total=0
    def run(name,x,y,r,k,owners,ign=False):
        global total
        stats,fb=measure(x,y,r,k,owners,ign)
        assert stats and fb==0,(name,fb)
        for i,z in enumerate(stats): print(','.join(map(str,(name,len(y),fb,i,*z[1:]))))
        total+=sum(s[0] for s in stats)
    for r,half,seed in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:
        g=np.random.default_rng(seed);x=cloud(g,5700,half);y=cloud(g,256,half)
        run('cluster' if half==4 else str(r),x,y,r,64,40)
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
