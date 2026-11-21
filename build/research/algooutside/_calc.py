"""algo-outside / 04 Radius: cycle-budget & score arithmetic for REPORT.md.
Pure arithmetic, no measurement, no network. Every input is either a cited
constant or marked [UNVERIFIED] at its definition site.
"""
import math

F = 1.8e9          # Hz  [UNVERIFIED] 1.803 GHz measured elsewhere; 1.8 used for the budget formula
CORES = 40         # AIV on 910B3 (c2/c8 = 20)
UB_BW = 231.0      # B/cyc measured effective UB bandwidth
HBM = 650e9        # B/s measured HBM stream bandwidth
TB = [6.660, 4.673, 35.377, 103.879, 88.281, 58.321, 6.713, 5.013]   # user-supplied tbest, us
T  = [18.163, 15.440, 92.935, 1572.428, 1024.237, 592.768, 22.053, 19.157]

def score(t, tb):
    return 100.0 / (1.0 + math.log(t / tb) / math.log(1.5))

print("=== score table (tbest = user-supplied 8 values) ===")
tot = 0.0
for i in range(8):
    s = score(T[i], TB[i])
    tot += s
    print(f"c{i+1}: t={T[i]:9.3f} tbest={TB[i]:8.3f} ratio={T[i]/TB[i]:7.2f} score={s:6.2f}")
print(f"mean = {tot/8:.2f}")

print()
print("=== per-case allowance: what cyc/pair must we hit to reach tbest ===")
# W = pair-evaluations per case (m*n or measured m*scanned-per-query)
# status of each number is printed so it can be marked [UNVERIFIED] in the report
W = {
 1: (75*2048,      "m=75 (M*K=2400), n=2048 guessed"),
 2: (20*2048,      "m=20, n=2048 guessed, bx>1"),
 3: (1210*4096,    "m=1210/n=4096 = devlab c3 shape"),
 4: (1.50e8,       "MEASURED P=7.3e4 (query,block) x 2048"),
 5: (9.8e7,        "inferred from t5 and 1.33 pairs/cyc/core"),
 6: (3.2e4*512,    "m=3.2e4, NB=512 single block, k<64"),
 7: (77*2048,      "m=77, n=2048 guessed"),
 8: (20*2048,      "m=20, n=2048 guessed, by>1"),
}
for i in range(1, 9):
    w, note = W[i]
    c = 20 if i in (2, 8) else CORES
    allowed = TB[i-1]*1e-6*c*F          # core-cycles affordable at tbest
    xstar = allowed/w                   # cyc/pair needed
    cur = w/(T[i-1]*1e-6*c*F)           # pairs/cyc/core now
    print(f"c{i}: W={w:9.3e} ({note}) C={c} allowed={allowed:9.3e}cc "
          f"X*={xstar:7.4f} cyc/pair | now {cur:5.2f} pairs/cyc/C (= {1/cur:5.3f} cyc/pair)")

print()
print("=== T(us) as a function of unit price, per case ===")
for X in (0.05, 0.2, 0.6, 0.755):
    row = []
    for i in range(1, 9):
        w, _ = W[i]
        c = 20 if i in (2, 8) else CORES
        row.append(w*X/(c*F)*1e6)
    print(f"X={X:5.3f} cyc/pair -> " + " ".join(f"{v:9.1f}" for v in row))

print()
print("=== compulsory traffic (c4/c5/c6) ===")
def traffic(m, k, d, bpp, n):
    out = 2*m*k*8
    x   = CORES*n*d*bpp
    y   = m*d*4
    ptr = 8*8
    return out, x, y, out+x+y+ptr

for name, m, k, d, bpp, n in (
    ("c4 n=26000",  2.6e4, 64, 2, 4, 26000),
    ("c4 n=131071", 2.6e4, 64, 2, 4, 131071),
    ("c5 n=26000",  3.3e4, 64, 3, 2, 26000),
    ("c5 n=131071", 3.3e4, 64, 3, 2, 131071),
    ("c6",          3.2e4, 32, 2, 4, 2048),
):
    out, x, y, tot = traffic(m, k, d, bpp, n)
    print(f"{name:13s} out={out/1e6:6.2f}MB xread={x/1e6:6.2f}MB y={y/1e3:6.1f}KB "
          f"total={tot/1e6:6.2f}MB -> {tot/HBM*1e6:6.1f} us")

print()
print("=== candidate score deltas (mean gain over 8 cases) ===")
cands = {
 "gamma c4=0.09":  {(4): 0.09e0},
}
def gain(pairs):   # pairs = {case: new_t}
    tot_old = sum(score(T[i-1], TB[i-1]) for i in range(1, 9))
    tot_new = tot_old
    for c, tn in pairs.items():
        tot_new += score(tn, TB[c-1]) - score(T[c-1], TB[c-1])
    return (tot_new-tot_old)/8, tot_new/8

sets = {
 "beta c4=300":        {4: 300},
 "beta c4=250,c5=220": {4: 250, 5: 220},
 "beta c4=200,c5=180": {4: 200, 5: 180},
 "gamma c4=170":       {4: 170},
 "gamma c4=170,c5=150":{4: 170, 5: 150},
 "gamma c4=170,c5=150,c6=150": {4: 170, 5: 150, 6: 150},
 "gamma2 c4=110,c5=90,c6=110": {4: 110, 5: 90, 6: 110},
 "gamma_pilot c6=200": {6: 200},
 "alpha+ c6=430":      {6: 430},
 "c3=45 (fixed cost gone)": {3: 45},
 "c3=70":              {3: 70},
 "c1=12,c7=13":        {1: 12, 7: 13},
}
for k, v in sets.items():
    d, nm = gain(v)
    print(f"{k:28s} -> mean {nm:6.2f}  (gain {d:+.2f})")

print()
print("=== gamma timing build-up for c4/c5/c6 ===")
for name, Wp, bpin, C in (("c4", 1.5e8, 4, 40), ("c5", 9.8e7, 4, 40), ("c6", 3.2e4*512, 4, 40)):
    fixpipe = Wp*bpin/(130.0*C*F)*1e6      # 130 B/cyc/core L0C->UB export [UNVERIFIED]
    cmp_ub  = Wp*bpin/(UB_BW*C*F)*1e6      # AIV side read of the same bytes
    extract = Wp*0.13/(C*F)*1e6            # 0.13 cyc/pair for first-K bit extraction [UNVERIFIED]
    print(f"{name}: fixpipe={fixpipe:6.1f} cmp={cmp_ub:6.1f} extract={extract:6.1f} "
          f"sum={fixpipe+cmp_ub+extract:6.1f} us")

print()
print("=== beta timing build-up for c4 ===")
m, n, cand, hits, K = 2.6e4, 26000, 1345, 470, 64
build = 2*(n*12)/(UB_BW*F)*1e6            # 2 passes over x: 8B read + 4B write
scan  = m*cand*0.2/(CORES*F)*1e6
for rep in (0.5, 1.5, 8.0):
    rep_t = m*hits*rep/(CORES*F)*1e6
    print(f"beta repair={rep:4.1f} cyc/hit -> build={build:.1f} scan={scan:.1f} repair={rep_t:6.1f} "
          f"total~{build+scan+rep_t:6.1f} us (+write 41 overlap)")
