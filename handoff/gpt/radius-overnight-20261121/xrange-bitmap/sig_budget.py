"""Count same-input group reuse on the QBox replays; no hardware costs assumed."""
import argparse
from pathlib import Path
import numpy as np
from model import NB, K, square, exact, prefix

C,K0,R=512,64,np.float32(.1875)
RR=R*R


def bitmap_key(t,q):
    v = square(t[None,:], q[:,None]) > RR
    ids=np.arange(len(t))[None,:]
    a=np.max(np.where(v & (t[None,:]<q[:,None]),ids,-1),axis=1)
    b=np.min(np.where(v & (t[None,:]>q[:,None]),ids,len(t)),axis=1)
    return a,b


def bm_budget(x,y,bins):
    v=[prefix(x[:,a],bins) for a in range(2)]
    key=np.column_stack([w for a in range(2) for w in bitmap_key(v[a][0],y[:,a])])
    groups, inv, cnt=np.unique(key,axis=0,return_inverse=True,return_counts=True)
    full=(1<<len(x))-1
    allc=np.zeros(len(groups),dtype=np.int32)
    for b,(lx,hx,ly,hy) in enumerate(groups):
        a,c=v[0][1],v[1][1]
        l0=0 if lx==-1 else a[lx]
        h0=full if hx==len(a) else a[hx]
        l1=0 if ly==-1 else c[ly]
        h1=full if hy==len(c) else c[hy]
        both=(h0-l0)&(h1-l1)
        allc[b]=both.bit_count()
        # Witness for every nonempty signature group on this tile.
        for q in y[inv==b]:
            h=np.flatnonzero(exact(x,q,RR))
            assert all(both>>int(j)&1 for j in h)
    al=(len(x)+63)//64*64
    padded=(allc+63)//64*64
    win=(padded!=0)&(padded*2<=al)
    lanes=np.where(padded*2<=al,padded,al)
    return np.array((np.dot(lanes,cnt),len(groups),len(y),
                     np.count_nonzero(win),np.dot(win,cnt)),dtype=np.int64)


def qb_budget(x,y,active,side):
    # Same quadrants and actual extrema as published QBox; build from all
    # slab queries, including those that become inactive in later tiles.
    lower=y.min(0); w=y.max(0)-lower
    z=np.subtract(y,lower,dtype=np.float32)
    key=(z[:,:,None]>=w[None,:,None]*np.arange(1,side,dtype=np.float32)[None,None,:]/side).sum(axis=2)
    key=key[:,0]+side*key[:,1]
    al=(len(x)+63)//64*64
    scan=attempt=pack=lanes=0
    for g in range(side*side):
        u=(key==g)
        k=int(np.count_nonzero(u&active))
        if not k: continue
        if k<16:
            scan+=k*al
            continue
        a=y[u].min(0); b=y[u].max(0)
        d=np.maximum(np.subtract(x,b,dtype=np.float32),np.float32(0))
        d+=np.minimum(np.subtract(x,a,dtype=np.float32),np.float32(0))
        d2=d*d
        n=int(np.count_nonzero((d2[:,0]+d2[:,1])<=RR))
        p=(n+63)//64*64
        attempt+=1
        if p*2<=al:
            scan+=p*k
            if p:
                pack+=1
                lanes+=n
        else:
            scan+=al*k
    return np.array((scan,attempt,pack,lanes),dtype=np.int64)


def read(path):
    x,y=[np.fromfile(path/f'{c}.bin','<f4').reshape(-1,2) for c in ('x','y')]
    return x,y


def analyze(x,y):
    dense=0
    totals=[np.zeros(4,np.int64),np.zeros(4,np.int64),np.zeros(5,np.int64)]
    for s in range(0,len(y),C):
        q=y[s:s+C]
        hit=np.zeros(len(q),np.int32)
        for b in range(0,len(x),NB):
            a=x[b:b+NB]
            live=hit<K0
            if not live.any(): break
            ql=q[live]
            dense+=len(ql)*((len(a)+63)//64*64)
            totals[0]+=qb_budget(a,q,live,2)
            totals[1]+=qb_budget(a,q,live,4)
            totals[2]+=bm_budget(a,ql,8)
            d=a[None,:,:]-ql[:,None,:]
            ds=d*d
            hit[live]+=np.count_nonzero(ds[:,:,0]+ds[:,:,1]<=RR,axis=1)
    t2,t4,tb=totals
    print(f'dense padded exact lanes {dense:,}')
    for n,o in [('QBox2',t2),('QBox4',t4)]:
        print(f'{n}: exact {o[0]/dense:.4f} of dense; bounds/index packs {o[1]:,}; coordinate packs {o[2]:,}, {o[3]:,} candidate points across those packs')
    print(f'Bitmap8: exact {tb[0]/dense:.4f} of dense; build-combine per signature {tb[1]:,} vs per query {tb[2]:,}; coordinate packs {tb[3]:,} vs per query {tb[4]:,}')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('fixtures',type=Path,nargs='+')
    args=p.parse_args()
    for f in args.fixtures:
        print(f.name)
        analyze(*read(f))
