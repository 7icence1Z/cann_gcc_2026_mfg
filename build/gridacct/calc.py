# -*- coding: utf-8 -*-
"""gridacct: c4/c5 landing gates + GridScan/UbDirect cycle ledger.  read-only analysis."""
import math

P_GM = 73.0      # calibrated: __gm__ scalar read/store
P_UB = 7.4       # calibrated: UB scalar access
P_WORD = 15.5    # calibrated: mask-word scan
P_BAR = 1.04     # calibrated: one PipeBarrier<PIPE_ALL>

def fourstep(t, tbest):
    r = t / tbest
    return r, math.log(r), math.log(r)/0.405465, 1+math.log(r)/0.405465, 100.0/(1+math.log(r)/0.405465)

print("=== Q1: armWorth thresholds  (L3512-3513) ===")
for name, nlo, nhi in [("c4", 16384, 24576), ("c5", 57344, 65536)]:
    for n in (nlo, nhi):
        base = n*(0.156 - 6.0/128.0) - 1400.0
        # need n*(0.109125 - 128/m) > 1400  ->  m > 128/(0.109125-1400/n)
        thr = 128.0/((0.156 - 6.0/128.0) - 1400.0/n)
        print(f"  {name} n={n:6d}  A=n*(0.156-6/128)-1400={base:9.1f}  flip m*={thr:8.1f}")
for n in (24025, 61440):
    thr = 128.0/((0.156 - 6.0/128.0) - 1400.0/n)
    print(f"  typical n={n}: m*={thr:8.1f}")

print("\n=== armWorth at assumed/measured m ===")
for cell, n, m, tag in [("c3",17515,346,"notes"),("c4",24025,7585,"v2337-table"),("c5",61440,5100,"measured"),("c6",1960,15232,"fixture")]:
    w = n*(0.156-6.0/128.0) - 1400.0 - n*128.0/m
    print(f"  {cell} n={n} m={m} [{tag}] -> armWorth={w:+9.1f}  {'TRUE' if w>0 else 'FALSE'}")

print("\n=== Q2 c3 ledger (GridScan<2,true>, m=346) ===")
m3, n3, NB = 346, 17515, 2048
nblk3 = (n3+NB-1)//NB
als = [NB]*(nblk3-1) + [((n3-(nblk3-1)*NB)+63)//64*64]
print(f"  nblk={nblk3}  al per block={als}  sum al={sum(als)}  nq/core={m3/40:.2f}")
meas3 = 66.439*1800*40/m3
print(f"  measured per query (all-core aggregate) = {meas3:.1f} cycle")
# solve mu with h=37
h = 37
scalar = len(als)*3*P_UB + len(als)*P_UB
deint_lanes = sum(2*al*2 for al in als)          # two GatherMask over nvu*DD lanes each
deint = deint_lanes/(m3/40)
hit = h*(P_UB/2 + 2*P_UB)                        # packed sel2 read + 2 UB writes (burst)
vec_lanes = 7*sum(als)                           # 6 ops + GatherMask per query-block
mu = (meas3 - scalar - hit - 20.0) / (vec_lanes + deint)
print(f"  vec lanes/query={vec_lanes}  deint lanes/query={deint:.0f}  scalar={scalar:.0f}  hit({h})={hit:.0f}")
print(f"  => calibrated mu = {mu:.5f} cycle/lane  (= {mu*64:.2f} x hardware peak 1/64)")
print(f"  shares: vector {7*sum(als)*mu/meas3:.3f}  hit {hit/meas3:.3f}  deint {deint*mu/meas3:.3f}  scalar {scalar/meas3:.3f}")

print("\n=== Q2 c4 ledger, GridScan hypothesis ===")
n4 = 24025
nblk4 = (n4+NB-1)//NB
al4 = [NB]*(nblk4-1) + [((n4-(nblk4-1)*NB)+63)//64*64]
print(f"  nblk={nblk4} al={al4} sum={sum(al4)}")
meas4 = 415.463*1800*40
def c4_cost(m4, mu, h):
    nq = m4/40.0
    vec = 7*sum(al4)*mu
    scalar = nblk4*(3*P_UB+P_UB)
    deint = sum(2*al*2 for al in al4)*mu/nq
    hitc = h*(P_UB/2 + 2*P_UB)     # burst path (m<2560)
    return vec+scalar+deint+hitc+24.0
m4 = 1600.0
for _ in range(60):
    m4 = meas4/c4_cost(m4, mu, h)
print(f"  self-consistent m(c4) [GridScan, mu={mu:.4f}, h={h}] = {m4:.0f}")
c = c4_cost(m4, mu, h)
print(f"  per query={c:.0f}  per (q,block)={c/nblk4:.0f}  nq/core={m4/40:.1f}")
print(f"  shares: vector {7*sum(al4)*mu/c:.3f} hit {h*18.5/c:.3f} scalar {nblk4*29.6/c:.3f} deint {sum(2*al*2 for al in al4)*mu/(m4/40)/c:.3f}")
print(f"  segGate(=nq*k>4096)? nq*k={m4/40*64:.0f}  burst(nslot<=4096)? nslot={m4/40*64:.0f}")
# alternative: m=7585 grid lower bound
print("\n  if m(c4)=7585 were GridScan: per (q,block) budget = %.0f cycle" % (meas4/7585/nblk4))
print("    seg-path mandatory mask-word reads alone: %d words x %.1f = %.0f / block = %.0f / query" % (32, P_UB, 32*P_UB, 32*P_UB*nblk4))
print("    => needs >= %.0f cycle/query = >= %.0f us at m=7585" % (32*P_UB*nblk4, (7585*32*P_UB*nblk4)/40/1800))

print("\n=== cells world: c4/c5 per-query budgets ===")
for cell, t, m in [("c4",415.463,7585),("c5",193.203,5100)]:
    cyc = t*1800*40/m
    print(f"  {cell}: m={m}  per query = {cyc:.0f} cycle; champ tbest per query = ", end="")
    tb = 78.863 if cell=="c4" else 58.754
    print(f"{tb*1800*40/m:.0f} cycle; ratio {cyc/(tb*1800*40/m):.2f}x")

print("\n=== Q3 c6 UbDirect ===")
# fast path: 8 queries share one 4096-lane chain
lanes_fast = (6*4096 + 8*512)/8      # per query
print(f"  fast path lanes/query = {lanes_fast:.0f}")
for mu6 in (0.035, 0.06, mu):
    cq = lanes_fast*mu6 + 8*P_UB/8 + 2*P_BAR/8 + 40
    print(f"  mu={mu6:.3f}: C_query~{cq:.0f} -> m(c6)~{180.790*1800*40/cq:.0f}")
print(f"  at m=15232 fixture: per query = {180.790*1800*40/15232:.0f} cycle")

print("\n=== Q4 scoring (four step) ===")
for cell, t, tb in [("c3",66.439,30.554),("c4",415.463,78.863),("c5",193.203,58.754),("c6",180.790,30.931)]:
    r,l,d,s,sc = fourstep(t,tb)
    print(f"  {cell}: {t}/{tb} r={r:.4f} ln={l:.5f} /ln1.5={d:.5f} 1+x={s:.5f} score={sc:.3f} avg={sc/8:.3f}")
print()
for cell, t, tb, tgt in [("c3",66.439,30.554,40.0),("c4",415.463,78.863,200.0),("c4",415.463,78.863,100.0),
                          ("c5",193.203,58.754,120.0),("c6",180.790,30.931,100.0),("c6",180.790,30.931,60.0)]:
    _,_,_,_,s0 = fourstep(t,tb); _,_,_,_,s1 = fourstep(tgt,tb)
    print(f"  {cell} {t}->{tgt}: {s0:.2f} -> {s1:.2f}  dScore={s1-s0:+.2f}  dAvg={(s1-s0)/8:+.3f}")
