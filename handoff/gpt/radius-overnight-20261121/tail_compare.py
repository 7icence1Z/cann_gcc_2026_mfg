"""Compare staged scanner costs on supplied per-query Kth positions, offline.
Use one zero-based Kth j per line in original query order, -1 for never full.
Assumes one resident block, aligned rows, and contiguous source ownership.
"""
import argparse
from bisect import bisect_right
from math import ceil

PLANS = {
    "dense": (2048,),
    "two": (128, 2048),
    "quad": (128, 256, 768, 2048),
    "geometric": (128, 256, 512, 1024, 2048),
    "fixed128": tuple(range(128,2049,128)),
}

def report(stops, n, cores, stage_lane_equiv):
    assert 1 <= n <= 2048 and 1 <= cores <= len(stops)
    assert all(j == -1 or 0 <= j < n for j in stops)
    assert stage_lane_equiv >= 0
    stops = [n-1 if j==-1 else j for j in stops]
    m=len(stops)
    for name,points in PLANS.items():
        costs=[]
        for i in range(cores):
            q0,q1=m*i//cores,m*(i+1)//cores
            stages=lanes=0
            for j in stops[q0:q1]:
                s=bisect_right(points,j)
                stages+=s+1
                lanes+=ceil(min(points[s],n)/64)*64
            costs.append((lanes+stages*stage_lane_equiv,i,lanes,stages))
        costs.sort()
        mean=sum(c[0] for c in costs)/cores
        p95=costs[ceil(.95*cores)-1][0]
        worst,idx,l,s=costs[-1]
        print(f"{name:>9} mean={mean:g} p95={p95:g} max={worst:g} core={idx} lanes={l} stages={s}")
    print("All outputs are weighted work units, not elapsed time.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--n", type=int, default=2048)
    p.add_argument("--cores",type=int,default=40)
    p.add_argument("--stage",type=float,default=128,help="Illustrative cost or measured H/beta in lane-equivalents")
    p.add_argument("--stops",help="Optional text file with one zero-based j per line; -1 means never full")
    a=p.parse_args()
    if a.stops:
        with open(a.stops) as f:
            report([int(x) for x in f if x.strip()],a.n,a.cores,a.stage)
    else:
        if (a.n,a.cores)!=(2048,40): p.error("demo fixes n=2048 and cores=40")
        for clustered in (False,True):
            c=[16]*4+[0]*36 if clustered else [2]*24+[1]*16
            print("clustered" if clustered else "spread")
            report([j for k in c for j in [127]*(16-k)+[2047]*k],a.n,a.cores,a.stage)
