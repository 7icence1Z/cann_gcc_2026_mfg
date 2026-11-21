"""CPU-only falsifier for transporting 64-query rectangular Cube tiles.

Illustrative 149.5M baseline visited pairs, 780 us goal, 75 us nonoverlapped
MIX, 650 GB/s aggregate HBM and 2 B roundtrip per state imply an optimistic
1.53x pair-inflation ceiling if all states hit HBM. It credits zero extra
compute, synchronization, packing or exact output. A hot ring changes that
budget. No judge dimensions or real distribution are inferred.
Cube work optimistically retires immediately once ALL 64 queries finish,
without charged padding of a partial group, sorting, or synchronization.
"""
import numpy as np
RNG=np.random.default_rng(20261121)
X=32768
M=4096
QT=64
XT=64
K=64
B=2048

def clocks(finish):
    finish=np.maximum(finish,1).clip(max=X)
    scalar=finish.sum()
    # Credit old GridScan the actual rounded-up width per query incl. last chunk.
    old=np.minimum(((finish+B-1)//B)*B,X).sum()
    hi=finish.reshape(-1,QT).max(axis=1)
    rect=np.minimum(((hi+XT-1)//XT)*XT,X).sum()*QT
    return scalar,old,rect

def run(label,finish):
    a,b,c=clocks(finish)
    print(f"{label:23s} Cube vs ideal {c/a:6.2f}x; vs 2048-visit {c/b:6.2f}x; "
          f"passes HBM-only 1.53x ceiling: {c/b<=1.53}")
    return c/b

def main():
    run("even p=.018",RNG.negative_binomial(K,.018,M)+K)
    run("even p=.0021",RNG.negative_binomial(K,.0021,M)+K)
    d=RNG.negative_binomial(K,.018,M)+K
    d[::QT]=X  # same number of unfilled queries, one per group vs clustered
    assert run("1 unfilled/group", d)>4
    d=np.sort(d)
    assert run("same counts, grouped", d)<2
    adversary=np.ones(M,dtype=np.int64);adversary[::QT]=X
    run("63 immediate, 1 empty",adversary)
if __name__=="__main__":main()
