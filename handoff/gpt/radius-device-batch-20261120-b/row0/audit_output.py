"""CPU proof-oriented geometry/bytes audit, independent of the kernel generator."""
import random

def units(lo,hi,phase):
    p=((64-phase)&63)//8
    return lo + ((p-lo)&7), hi - ((hi-p)&7)

def covers(m,k,cores,phase):
    e=m*k
    p0=((64-phase)&63)//8; p1=(p0-e)&7
    ceil8=lambda s,p: min(e,s+((p-s)&7))
    for c in range(cores):
        low=(m*c//cores)*k; high=(m*(c+1)//cores)*k
        a=0 if c==0 else ceil8(low,p0)
        b=e if c==cores-1 else ceil8(high,p0)
        u=min(p1,e) if c==0 else ceil8(low,p1)
        v=e if c==cores-1 else ceil8(high,p1)
        yield c,min(a,b),b,min(u,v),v
        if p1 and b==e and a<b: yield c,0,0,0,min(p1,e)

def case(m,k,cores,phase,group,cap,rng):
    e=m*k
    counts=[rng.randrange(k+1) for _ in range(m)]
    counts[0]=0; counts[-1]=k
    out={}
    line_owner={}
    dma_lines=set()
    nburst=0; stage=0
    def emit(row,s,val,c,dma=False):
        idx=row*e+s
        assert idx not in out
        out[idx]=val
        cl=(phase+8*idx)//64
        assert line_owner.setdefault(cl,c)==c
        if dma:
            assert row==0
            dma_lines.add(cl)
    for c,a,b,u,v in covers(m,k,cores,phase):
        v0=[(l//k,(r+k-1)//k) for l,r in ((a,b),(u,v)) if r>l]
        if not v0: continue
        q0=min(t[0] for t in v0); q1=max(t[1] for t in v0)
        for qb in range(q0,q1,group):
            qe=min(qb+group,q1)
            lo=max(a,qb*k); hi=min(b,qe*k)
            L,H=units(lo,hi,phase)
            if k<64 or H<=L: L=H=0
            for s in range(lo,hi):
                if not L<=s<H: emit(0,s,s//k if s%k<counts[s//k] else -1,c)
            for s in range(max(u,qb*k),min(v,qe*k)):
                x=s//k
                emit(1,s,100000+s if s%k<counts[x] else -1,c)
            for head in range(L,H,cap):
                tail=min(head+cap,H)
                assert (phase+8*head)%64==0 and (tail-head)%8==0 and a<=head<tail<=b
                # Independently walk runs like the staging code, checking all slots.
                q,rank=divmod(head,k); p=head
                while p<tail:
                    nh=counts[q]
                    hit=rank<nh
                    run=min(tail-p,(nh if hit else k)-rank)
                    for s in range(p,p+run):
                        emit(0,s,q if hit else -1,c,True)
                    p+=run; rank+=run
                    if rank==k: q+=1; rank=0
                stage+=tail-head; nburst+=1
    assert len(out)==2*e and stage==8*len(dma_lines)
    for s in range(e):
        q,r=divmod(s,k); hit=r<counts[q]
        assert out[s]==(q if hit else -1)
        assert out[e+s]==(100000+s if hit else -1)
    return stage,nburst

if __name__=="__main__":
    r=random.Random(20261120); n=0; stage=0; burst=0
    for off in range(0,64,8):
        for k in (1,3,7,8,63,64,65,127,128):
            for m,c in [(1,40),(7,40),(53,1),(53,40),(67,17)]:
                x,y=case(m,k,c,off,17,64,r)
                stage+=x; burst+=y; n+=1
        x,y=case(520,65,1,off,512,1024,r)
        stage+=x; burst+=y; n+=1
    print(f"OWNERSHIP_PASS {n} layouts, {stage} deferred slots, {burst} checked bursts")
    print("Prompt reconstruction, not observed shape: c, logical_MB, baseline_GBs, tbest_GBs, minus24pct_GBs")
    for c,k,a,b in [(4,3.19e6,1572.428,203.301),(5,2.08e6,1024.237,125.519)]:
        print(c,16*k/1e6,*(round(16*k/t/1000,2) for t in (a,b,.76*a)))
