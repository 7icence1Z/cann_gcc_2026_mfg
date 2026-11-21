"""CPU census for scalar, index-only and packed stable streams."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'flat_mask'))
from replay import flat_lookup, old, axis, cloud, nearest
import numpy as np
BASE=np.uint32(0x3f800000)
NB=2048

def compare(mask,n):
    stored=np.asarray(mask,np.uint32)|BASE
    j=np.arange(len(stored),dtype=np.uint32)
    # Padded compare may see dirty live bits. Gather uses true count n.
    sel=(stored.view(np.float32)>np.float32(1))[:n]
    index=(j[:n]*8)[sel]
    route_index=np.stack([index//8,stored[index//8]&65535],axis=1)
    words=(stored+(j<<16))[:n][sel]
    assert not len(words) or int(words.max())<=0x477fffff
    route_packed=np.stack([(words-BASE)>>16,words&65535],axis=1)
    want=np.array([(i,int(v)) for i,v in enumerate(mask[:n]) if v],np.uint32).reshape(-1,2)
    np.testing.assert_array_equal(route_packed,want)
    np.testing.assert_array_equal(route_index,want)
    return len(want)

def run(r,half,seed):
    g=np.random.default_rng(seed)
    x=cloud(g,5700,half); y=cloud(g,256,half)
    r2=np.float32(r)*np.float32(r)
    e=(int(np.float32(r2).view(np.uint32))//(1<<23)+1)//2-63
    keys=np.floor(np.ldexp(y.astype(np.float64),-e)).astype(np.int64)//2
    xx=nearest(x,e)
    dest=live=lanes=pages=0
    for owner in np.array_split(np.arange(len(y)),40):
        cells=list(dict.fromkeys(map(tuple,keys[owner])))
        a=[axis([int(q[d]) for q in cells]) for d in (0,1)]
        m,_=flat_lookup(a,xx)
        if m is None:continue
        dest+=1
        for i in range(0,len(x),NB):
            ct=len(m[i:i+NB]); tail=(-ct)%64
            dirty=np.pad(m[i:i+NB],(0,tail),'constant',constant_values=65535)
            live+=compare(dirty,ct);lanes+=ct;pages+=1
    print(r,half,dest,pages,lanes,live,float(live)/lanes,lanes-2*live)

if __name__=='__main__':
    # All masks at three interleaved positions, partial tile, empty and dense.
    m=np.arange(65536,dtype=np.uint32)
    for j in (0,1024,2047):
        w=BASE+(np.uint32(j)<<16)+m
        assert np.array_equal(((w-BASE)>>16),np.full(len(m),j))
        assert np.array_equal(w&65535,m)
    for n in (0,1,31,32,63,64,65,127,2047,2048):
        for x in (0,1,32768,65535):
            m=np.zeros(NB,dtype=np.uint16);m[:n]=x;m[n:]=65535
            assert compare(m,n)==(n if x else 0)
    print('r half owners tiles valid retained retained_fraction scalar_load_savings_index_only')
    for p in [(1,400,1101),(6,400,1106),(30,400,1130),(100,400,1200),(100,4,1110)]:run(*p)
