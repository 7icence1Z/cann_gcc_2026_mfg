"""Deterministic counterexamples and optimistic scanner-side bounds. CPU only."""
from math import ceil

K = 64

def eval_order(xs, nlimit=None, ignore_same=False, query_idx=0):
    js = [j for j,x in enumerate(xs[:nlimit]) if x*x <= 1 and not (ignore_same and j == query_idx)]
    return js[:K] + [-1] * max(0, K-len(js))

def make(n, hits):
    a = [2]*n
    for j in hits: a[j] = 0
    return a

CASES = {
    "one-block early": (2048,range(64),False),
    "many-block early": (2049,range(64),False),
    "many-block late": (4097,range(1984,2048),False),
    "self excluded, Kth j=127": (2048,[0,*range(64,128)],True),
    "self excluded, Kth j=128": (2048,[0,*range(65,129)],True),
    "late to second block": (2049,[*range(63),2048],False),
}
for name,(n,hits,ign) in CASES.items():
    a = make(n,hits)
    out=eval_order(a,ignore_same=ign)
    cut=eval_order(a,2048,ignore_same=ign)
    j=out[-1]
    print(f"{name}: n={n}; last={j}; full={j>=0}; first-tile agrees={out==cut}; min_128_stages={ceil((j+1)/128)}")
assert eval_order(make(2049,range(64)))==eval_order(make(2049,range(64)),2048)
assert eval_order(make(4097,range(1984,2048)))==eval_order(make(4097,range(1984,2048)),2048)

print("Optimistic minimum time share for width-scalable work (n=2048; baseline 1565 us):")
for nstage in (1,2,4,16):
    gain = 1-(nstage*128/2048)
    t = [f"{(1-goal/1565)/gain:.2%}" if gain and (1-goal/1565)/gain <= 1 else "impossible"
         for goal in (400,200)]
    print(f"stages={nstage} -> 400us {t[0]}, 200us {t[1]}")
