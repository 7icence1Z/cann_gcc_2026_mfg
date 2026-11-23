"""Fast exact-semantics differential fuzz for Radius reference routes."""
from __future__ import annotations
import numpy as np
from reference_variants import baseline, VARIANTS

def main(seed=20261123, rounds=320):
    rng=np.random.default_rng(seed); tested=0
    radii=[-1.,0.,1e-4,.25,1.,10.,1e20,np.inf,np.nan]
    for _ in range(rounds):
        n=int(rng.integers(0,40)); m=int(rng.integers(0,12)); d=int(rng.integers(0,9)); k=int(rng.integers(0,25))
        x=rng.normal(size=(n,d)).astype(np.float32); y=rng.normal(size=(m,d)).astype(np.float32)
        if n and m and rng.random()<.45: x[int(rng.integers(n))]=y[int(rng.integers(m))]
        if n>1 and rng.random()<.3: x[1]=x[0]
        if n and d and rng.random()<.12: x[int(rng.integers(n)),int(rng.integers(d))] = np.nan
        if m and d and rng.random()<.12: y[int(rng.integers(m)),int(rng.integers(d))] = np.inf
        r=radii[int(rng.integers(len(radii)))]; ignore=bool(rng.integers(2))
        ref=baseline(x,y,r,k,ignore)
        for name,fn in VARIANTS.items():
            got=fn(x,y,r,k,ignore)
            if got.shape!=ref.shape or got.tobytes()!=ref.tobytes():
                raise AssertionError((name,n,m,d,k,r,ignore))
        tested+=1
    print(f'adversarial differential fuzz: {tested} cases x {len(VARIANTS)} variants = PASS')
if __name__=='__main__': main()
