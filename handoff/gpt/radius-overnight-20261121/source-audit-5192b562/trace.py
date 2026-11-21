"""Toy control-work model for pinned probe statement placement. Not a timing model.
v394 after mismatched event timing is hypothetical, NEVER assumed to work on hardware.
v396 stale bits are deliberately chosen, not predicted from CPU/hardware.
"""
from dataclasses import dataclass

@dataclass
class Work:
    blocks:int=0
    qtiles:int=0
    d2ops:int=0
    compares:int=0
    gathers:int=0
    live_calls:int=0
    pads:int=0
    event_set:int=0
    event_wait:int=0
    v398_visits:int=0
    qct_updates:int=0

def run(variant, hits, widths, stale=0, k=2):
    w=Work()
    qct=[0]*len(hits[0])
    retired=[]
    for bi,(row,n) in enumerate(zip(hits,widths)):
        if all(c==k for c in qct): break
        if bi==0 and variant=='397': continue
        w.blocks+=1
        w.v398_visits+=variant=='398'
        for qi, nh in enumerate(row):
            if qct[qi]==k: continue
            w.qtiles+=1
            w.d2ops+=5
            w.compares+=variant!='396'
            w.gathers+=variant!='395'
            if variant=='395':
                w.event_set+=1
                w.event_wait+=1
                continue
            if variant=='396': nh=min(stale,n)
            if variant=='394':
                w.live_calls+=nh
                w.qct_updates+=nh
                w.event_set+=1
                continue
            accept=min(nh,k-qct[qi])
            w.live_calls+=accept
            qct[qi]+=accept
            w.qct_updates+=1
            if qct[qi]==k: retired.append((bi,qi))
        if variant!='395':
            w.event_set+=variant!='394'
            w.event_wait+=1
    w.pads=sum(k-c for c in qct)
    return (w,retired)

def main():
    fixtures={
        'one-and-dense-suffix': ([[2,2],[2,2],[1,1]],[8,8,1]),
        'split-and-dense-suffix': ([[2,1],[2,2],[1,1]],[8,8,1]),
        'one-and-empty-suffix': ([[2,2],[0,0],[0,0]],[8,8,1]),
        'single-physical-tile': ([[2,2]],[8])
    }
    for name,(h,n) in fixtures.items():
        print(name)
        for v in ('373','394','395','396','397','398'):
            modes=(0,8) if v=='396' else (0,)
            for stale in modes:
                print(v, (f'stale={stale}' if v=='396' else ''), *run(v,h,n,stale))
    assert run('373',*fixtures['one-and-dense-suffix'])[0].qtiles==2
    assert run('395',*fixtures['one-and-dense-suffix'])[0].qtiles==6
    assert run('394',*fixtures['one-and-dense-suffix'])[0].event_wait==3
    assert run('394',*fixtures['one-and-dense-suffix'])[0].event_set==6
    assert run('396',*fixtures['one-and-dense-suffix'],stale=0)[0].qtiles==6
    assert run('396',*fixtures['one-and-dense-suffix'],stale=8)[0].qtiles==2
    # Same visits in v397 despite different baseline retirement.
    a,b=fixtures['one-and-dense-suffix'],fixtures['split-and-dense-suffix']
    assert run('397',*a)==run('397',*b)
    assert run('373',*a)[0].qtiles!=run('373',*b)[0].qtiles

if __name__=='__main__': main()
