"""CPU reference and cost counts; neither a CANN kernel nor a timing model."""
import numpy as np

TILE=2048
GRAIN=64

def rnd64(m): return ((m+63)//64)*64
def d2(x,y):
    d=np.subtract(x,y,dtype=np.float32)
    z=np.multiply(d,d,dtype=np.float32)
    return np.add(z[:,0],z[:,1],dtype=np.float32)
def inverse(x,y,r,k,owners,ignore=False):
    # IDs influence grouping only. Every stored group's real extrema certify inclusion.
    # FP64 division here is neither necessary for correctness nor a device API proposal.
    bins=np.floor(y.astype(np.float64)/(2.01*float(r)))
    r2=np.float32(r)*np.float32(r)
    whole=[np.flatnonzero((d2(x,t)<=r2)&((np.arange(len(x))!=q) if ignore else True))[:k]
           for q,t in enumerate(y)]
    peaks=[]; dense=kept=tests=total_replicas=raw_refine=build_lanes=0
    for rows in np.array_split(np.arange(len(y)),owners):
        groups={}
        for q in rows: groups.setdefault(tuple(bins[q]),[]).append(int(q))
        out={int(q):[] for q in rows}
        L=C=R=E=B=0; peak=0
        for j0 in range(0,len(x),TILE):
            tile=x[j0:j0+TILE]; width=rnd64(len(tile)); arena=0
            for qs in groups.values():
                active=[q for q in qs if len(out[q])<k]
                if not active: continue
                # Free grouping metadata update by actual still-live extrema is NOT
                # assumed cheap on hardware; this count is optimistic for this build.
                lo=y[active].min(axis=0); hi=y[active].max(axis=0)
                near=np.maximum(lo,np.minimum(hi,tile))
                pos=np.flatnonzero(d2(tile,near)<=r2)
                cand=tile[pos]; grown=rnd64(len(pos)); arena+=grown
                ids=j0+pos
                R+=len(pos); E+=len(pos)*len(active); C+=grown*len(active)
                L+=width*len(active); B+=width
                for q in active:
                    good=(d2(cand,y[q])<=r2)&((ids!=q) if ignore else True)
                    out[q].extend(ids[good][:(k-len(out[q]))].tolist())
            peak=max(peak,arena)
        for q in rows: assert out[int(q)]==whole[int(q)].tolist(),(q,out[q],whole[int(q)])
        dense+=L; kept+=C; tests+=len(rows); total_replicas+=R; raw_refine+=E; build_lanes+=B
        peaks.append(4*peak)
    return dense,kept,build_lanes,total_replicas,raw_refine,max(peaks),tests

def cloud(g,m,half):
    return (g.integers(-half,half+1,size=(m,2))*.5).astype(np.float32)

if __name__=='__main__':
    print('r,cluster,owners,dense_padded,refine_padded,box_pairs,stored_ids,refine_raw,peak_index_bytes,rows,padded_frac,box_frac')
    all_rows=0
    for r,half,seed in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:
        g=np.random.default_rng(seed); x=cloud(g,5700,half); y=cloud(g,256,half)
        for own in (1,4,40):
            d,c,b,t,a,p,n=inverse(x,y,r,64,own)
            all_rows+=n
            print(f'{r},{half==4},{own},{d},{c},{b},{t},{a},{p},{n},{c/d:.5f},{b/d:.5f}')
    # Exact hits at a rounded edge, IDs across tile seam and cross-cell self skip.
    z=np.float32(1)
    x=np.full((4097,2),8,dtype=np.float32); x[:5]=0; x[2048:2115]=0
    x[11]=[z,0]; x[12]=[np.nextafter(z,np.float32(2)),0]
    x[4096]=[0,z]
    y=x[:30].copy(); y[:3,0]=[0,np.nextafter(z,np.float32(0)),np.nextafter(z,np.float32(2))]
    for k in (1,32,64,128):
        all_rows+=inverse(x,y,1,k,4,True)[-1]
    print('oracle_rows',all_rows)
