"""Compare stable point scatter with inverted bin bitmaps; CPU counts, not latency."""
from functools import partial
import numpy as np
from prototype import run, oracle, point_emit
from numeric_bins import numeric

def word_emit(slots,masks,nq,cap,c):
    words=(len(slots)+63)//64
    tables=[[[0]*words for _ in axis] for axis in masks]
    # Charge the whole memory even if bins stay empty; 2 scalar RMW/point.
    c['zero_words']+=sum(map(len, tables))*words
    for j,(x,y) in enumerate(slots):
        w,b=divmod(j,64); bit=1<<b
        tables[0][x][w]|=bit;tables[1][y][w]|=bit
    c['bin_updates']+=2*len(slots)
    pulled=[[] for _ in range(nq)]
    overflow=set()
    for q in range(nq):
        bit=1<<q
        cand=[[j for j,m in enumerate(a) if m&bit] for a in masks]
        c['bin_membership']+=sum(map(len,masks))
        if not cand[0] or not cand[1]:
            continue
        for w in range(words):
            ax,ay=0,0
            for j in cand[0]: ax|=tables[0][j][w]
            for j in cand[1]: ay|=tables[1][j][w]
            c['word_loads']+=len(cand[0])+len(cand[1])
            c['word_tests']+=1
            v=ax&ay
            if not v:
                continue
            c['popcounts']+=1
            if len(pulled[q])+v.bit_count()>cap:
                overflow.add(q)
                break
            while v:
                b=v&-v;v^=b
                pulled[q].append(64*w+b.bit_length()-1)
                c['candidate_events']+=1
    return pulled,overflow

def build_fixture(kind,n,m):
    g=np.random.default_rng(921533+n+m)
    x=g.uniform(-1,1,(n,2)).astype(np.float16)
    y=g.uniform(-1,1,(m,2)).astype(np.float16)
    r={'sparse':.018,'mid':.085,'outliers':.085,'diagonal':.085,
       'dense':2.9,'broad':.24,'late':.035,'mixed':.065}[kind]
    if kind=='outliers': x[1]=512; x[-2]=-512
    if kind=='diagonal':
        x[::2]=-.375;x[1::2]=.375
        y[::2]=[-.375,.375];y[1::2]=[.375,-.375]
    if kind=='late': x[:min(n,2048)]=4
    if kind=='mixed': x[:min(n,130)]=.25;y[::4]=.25
    return x,y,r

def cost(c):
    deg=4*c['point_probes']+2*c['candidate_events']
    # Optimistic: single charge for a bitmap RMW AND its OR accumulation
    # separately. Each logical term stays visible; labels do not mean cycles.
    words=(c['zero_words']+c['bin_updates']+c['bin_membership']+
           c['word_loads']+c['word_tests']+c['popcounts'])
    return deg+words

def run_case(n,m,w,kind,robust):
    x,y,r=build_fixture(kind,n,m)
    k=64
    exp=oracle(x,y,k,r,True)
    cs=[[],[]]
    builder=partial(numeric,robust=robust)
    for i in range(0,m,w):
        for s,emit in enumerate((point_emit,word_emit)):
            out,c=run(x,y[i:i+w],i,k,r,True,True,cap=128,build=builder,emit=emit)
            assert np.array_equal(out,exp[:,i:i+w]),(kind,i,s)
            cs[s].append(c)
        a,b=cs[0][-1],cs[1][-1]
        assert all(a[t]==b[t] for t in ('padded_lanes','exact_pairs','fallback_queries'))
    p=max(cs[0],key=cost);q=max(cs[1],key=cost)
    return cost(p),cost(q),p['candidate_events'],q['candidate_events'],q['word_loads'],q['bin_updates'],q['word_tests'],q['padded_lanes']

if __name__=='__main__':
    print('N M owner kind clipped point_proxy word_proxy point_events word_events word_loads word_updates word_tests word_padded_distance')
    count=0
    for n,m,w in ((2049,125,32),(5800,240,30),(8193,128,64)):
        for typ in ('sparse','mid','outliers','diagonal','dense','broad','late','mixed'):
            for robust in (False,True):
                print(n,m,w,typ,int(robust),*run_case(n,m,w,typ,robust));count+=1
    print(f'PASS {count} paired fixtures; two output rows exact vs oracle and identical fallback/exact-lane counts by owner')
