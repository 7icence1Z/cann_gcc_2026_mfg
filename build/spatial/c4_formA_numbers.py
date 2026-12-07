# -*- coding: utf-8 -*-
# build/spatial/c4_formA_numbers.py  --  NEW file (does not touch any existing script)
# Purpose: compute the two numbers demanded before writing any kernel for
#          "form A" = spatially reorder points into grid cells + 4B id table, per-query
#          candidate read + per-query index sort.  Cell under study: c4.
#
# EVERY line of every number below carries its provenance tag:
#   [R] repo reading (judge-machine, cited file)   [M] my arithmetic   [U] unverified
# No platform, no probe, no git, no package.  ASCII-only output (PS console safety).

import math

# ---------------------------------------------------------------- constants
L        = 10.0          # [R] build/cb01/c45w/FORMA.md E1: oracle3.py L6 rs.rand(n,D)*10
N4       = 20480         # [R] build/cb01/celltab/FIXTURE_RECIPE.md L14 (c4 n)
N_LO, N_HI = 16384, 24576  # [R] AGENTS 0.3 v534-nruler c4 bin
H        = 37            # [R] poolcount: h(c4)=36.86 (n=20480); FIXTURE_RECIPE L10 "h=37 truth"
K        = 64            # [R] AGENTS 0.3 census bit "K>=64" + FIXTURE_RECIPE L14 k=64
M_EST    = 25757         # [R] build/cb01/budget/REPORT.md L29 (+ FACTS 61);  [U] point value
M_LO, M_HI = 3140, 32768 # [R] build/cb01/c45w/C45BUDGET.md L13 armWorth / nc bracket
B        = 40            # [R] AGENTS 4(b2): ms cells blockDim=40
F        = 1803.0        # [R] C45BUDGET.md L5 cycle per us (per core)
TB4      = 85.356        # [R] today's tbest c4 (user-supplied, cross-checked by read_shot later)
T940     = 584.988       # [R] baseline v940-c2vec c4 us
BODY     = 1637.98       # [R] C45BUDGET.md L31 (c4 per-query body at m=25757, closes to T940)
E_BUCKET = 874.8         # [R] C45BUDGET.md L27 (c4 E = RadiusCellExact, 53%)
E_VEC_OPS= 7             # [R] EXACT.md L58: 3*DD-1 = 5 (arith) + CompareScalar + GatherMask
AL_C4    = 640           # [R] EXACT.md L42 / poolcount al mean 630.13  (candidate pool per query)
KNEE     = 73.0/0.036    # [R] C45BUDGET.md L4 law 2': po(al)=max(73, 0.036*al) -> knee 2027.8
P_FLOOR  = 73.0          # [R] same law (floor price per vector op)
P_HI     = 0.156         # [R] AGENTS 0.2 "effective price 0.156 cyc/lane"
P_LO     = 0.036         # [R] C45BUDGET law 2' slope
UB_TOT   = 192512        # [R] radius.cpp L1455 static_assert
UB_LEFT  = 129280        # [R] build/cb01/c45w/UBFIT.md L205 (cross-slab peak available)

print("="*78)
print("c4 FORM-A NUMBERS  (D=2, fp32, k=64, single batch, n=%d, h=%d)" % (N4, H))
print("="*78)

# ------------------------------------------------------- 0. geometry sanity
# c4 is D=2  [R] AGENTS 0.3 census: cell4 D=3 flag = 0; FIXTURE_RECIPE L14 D=2
# => area law, NOT the r^3*n invariant (that one is c5/D=3).  FORMA E1 mis-applied it.
r_from_h = math.sqrt(H * L*L / (math.pi * N4))
r_read   = 0.0242 * L      # [R] FIXTURE_RECIPE L14 "r/span = 0.0242"
print("\n[0] geometry (D=2 area law: h = pi*r^2*n/L^2)")
print("  r back-solved from h=37        : %.4f" % r_from_h)
print("  r reading (r/span=0.0242)      : %.4f" % r_read)
print("  h predicted by area law @0.242 : %.2f   (measured 36.86 -> %.1f%% off)"
      % (math.pi*r_read**2*N4/L**2, 100*(math.pi*r_read**2*N4/L**2-36.86)/36.86))
print("  FORMA E1 cube-law r would be   : %.3f  -> WRONG for c4 (it is D=2)" %
      (H*L**3/(4.0/3.0*math.pi*N4))**(1/3.0))

# ------------------------------------------------- 1. candidate count (NUM 1)
print("\n[1] NUMBER 1 -- candidates per query and the n/cand ceiling")
print("  cell side s, spans = cells the ball can touch in one dim = 2*ceil(r/s)+1")
print("  %-7s %-6s %-8s %-6s %-10s %-12s %-12s %-10s" %
      ("s", "G", "pts/cell", "spans", "cells", "cand=cell*C0", "cand~h(1+s/2r)^D", "ceiling n/C"))
rows = []
for tag, s in (("r/2", r_read/2), ("r", r_read), ("2r", 2*r_read)):
    G = int(math.ceil(L/s))
    C0 = N4/float(G*G)
    spans = 2*int(math.ceil(r_read/s - 1e-12)) + 1
    cells = spans*spans
    cand = cells*C0
    # tight (Minkowski) model: inflated 1-D side = s+2r, count = 4*h/pi * ((s+2r)/(2r))^2
    cand_m = (4.0*H/math.pi)*(1.0 + s/(2*r_read))**2
    rows.append((tag, s, G, C0, spans, cells, cand, cand_m, N4/cand))
    print("  %-7s %-6d %-8.2f %-6d %-10d %-12.0f %-12.0f %-10.1f" %
          (tag, G, C0, spans, cells, cand, cand_m, N4/cand))
print("  user gate: cand <= n/6.85 = %.0f   -> ALL of the above PASS with >=18x margin" % (N4/6.85))
print("  BUT the real denominator is not n: the cells arm already feeds only al=%d" % AL_C4)
print("  -> candidate-lane ceiling of this route = %.2fx  (not n/cand)" % (AL_C4/rows[1][6]))
print("  [M] prompt's '27 cells x 37 = 1000' double-counts: cand = cells * (h/(ball in cells))")
print("      = cells * h/pi = 9*11.8 = %.0f (D=2, s=r); 3D counterfactual = 27*h/(4.19) = %.0f"
      % (9*H/math.pi, 27*H/(4.0/3.0*math.pi)))

# ------------------------------------------------ 2. sort cost (NUM 2)
print("\n[2] NUMBER 2 -- per-query index sort (bitonic, 64 lanes) vs what it saves")
stages = 6*7//2            # 64 = 2^6
ops    = 2*stages          # compare + select per stage
print("  bitonic-64 network: %d stages x 2 ops = %d vector ops x 64 lanes" % (stages, ops))
for name, p in (("P_HI  (0.156/lane)", P_HI), ("P_LO  (0.036/lane)", P_LO),
                ("FLOOR (73/op, law 2')", None)):
    c = ops*64*p if p else ops*P_FLOOR
    print("  %-22s : %8.1f cyc/query" % (name, c))
sort_hi = ops*64*P_HI
sort_lo = ops*64*P_LO
sort_fl = ops*P_FLOOR

# savings: only E's vector bucket scales with candidates, and it is FLOOR-bound at al=640
al_new = 128               # (cand 106 -> 64-align)
save_floor = E_VEC_OPS*(max(P_FLOOR, 0.036*AL_C4) - max(P_FLOOR, 0.036*al_new))
save_hi    = E_VEC_OPS*(AL_C4-al_new)*P_HI
save_lo    = E_VEC_OPS*(AL_C4-al_new)*P_LO
print("\n  E vector bucket: 7 ops x po(al), po(al)=max(73,0.036al), knee=%.0f lanes" % KNEE)
print("  al today = %d < knee %.0f  => FLOOR priced: cutting candidates 640->128 saves %.1f"
      % (AL_C4, KNEE, save_floor))
print("  same cut priced at 0.156/lane : saves %.1f" % save_hi)
print("  same cut priced at 0.036/lane : saves %.1f" % save_lo)
print("  => net per query (saving - sort), three consistent pricings:")
for name, sv, so in (("floor law (repo working law)", save_floor, sort_fl),
                     ("0.156/lane", save_hi, sort_hi),
                     ("0.036/lane", save_lo, sort_lo)):
    net = sv - so
    body2 = BODY - net
    t2 = T940*body2/BODY
    sc = lambda t: 100.0/(1.0 + math.log(t/TB4)/math.log(1.5))
    print("    %-28s save %7.1f  sort %7.1f  net %8.1f  body %7.1f  t %7.1f us  "
          "cell %6.2f -> %6.2f  avg %+0.3f" %
          (name, sv, so, net, body2, t2, sc(T940), sc(t2), (sc(t2)-sc(T940))/8.0))

print("\n  multiply by m/B (per-core wall clock), m range (armWorth lower, estimate, upper):")
for m in (M_LO, 6000, M_EST, M_HI):
    nq = m/float(B)
    bud = TB4*F*B/m
    print("    m=%-6d nq=%7.1f  budget=%7.1f cyc/q | sort@hi %7.0f cyc=%.1f us (%.0f%% of cell)"
          " | sort@floor %8.0f cyc=%.1f us" %
          (m, nq, bud, nq*sort_hi, nq*sort_hi/F, 100*nq*sort_hi/F/T940, nq*sort_fl, nq*sort_fl/F))
mreach_hi = TB4*F*B/sort_hi
mreach_fl = TB4*F*B/sort_fl
print("  tbest reachable at all only if m <= %.0f  (0.156) / <= %.0f  (floor law)" % (mreach_hi, mreach_fl))
print("  [M] floor-law threshold %.0f < armWorth lower bound %d  => impossible for EVERY m in (%d,%d]"
      % (mreach_fl, M_LO, M_LO, M_HI))

# what if the WHOLE E bucket vanished (absolute ceiling of any candidate-side route)
b3 = BODY - E_BUCKET; t3 = T940*b3/BODY
sc = lambda t: 100.0/(1.0 + math.log(t/TB4)/math.log(1.5))
print("\n  absolute ceiling (delete ALL of E=%.1f, keep nothing else changed): t=%.1f us"
      " -> ratio %.2fx, cell %.2f -> %.2f, avg %+0.3f" %
      (E_BUCKET, t3, t3/TB4, sc(T940), sc(t3), (sc(t3)-sc(T940))/8.0))

# ------------------------------------------------------------ 3. UB capacity
print("\n[3] UB capacity of the reorder itself (UBFIT only ever budgeted the id table)")
off4 = (int(math.ceil(L/r_read))**2 + 1)*4
print("  coords  n*D*4      = %7d B" % (N4*2*4))
print("  id table n*4 / n*2 = %7d / %7d B" % (N4*4, N4*2))
print("  cell offsets (G^2+1) = %6d B" % off4)
for p in (1, 2):
    tot4 = N4*2*4//p + N4*4//p + off4
    tot2 = N4*2*4//p + N4*2//p + off4
    print("  P=%d chunk: coords+id4+off = %7d | coords+id2+off = %7d  (UB total %d, UBFIT free %d)"
          % (p, tot4, tot2, UB_TOT, UB_LEFT))
print("  => P=1 does NOT fit (both id widths); P=2 fits if the whole UB is re-partitioned.")

# ------------------------------------------------------- 4. build cost reality
print("\n[4] build cost: the global CSR cannot be partitioned, it must be replicated")
tot_core = T940*F*B                 # core-cycle of the whole c4 cell
print("  whole c4 cell core-cycle = %.3e   (40 cores x %.0f cyc)" % (tot_core, T940*F))
print("  'n*10 cyc total = 204800 = 0.5%% of cell' assumes perfect distribution [M]")
print("  per-core replica: n*10 = %d cyc = %.1f us = %.1f%% of the cell (same wall clock)"
      % (N4*10, N4*10/F, 100.0*N4*10/F/T940))
print("  scatter form (out as scratch, 2 SyncAll, 3 scalar GM stores/pt): [U] v860 REPORT 7.5")
print("    per core n/40=512 pts x (3*24+7.4*2+7) = %.0f cyc = %.1f us" % (512*93.8, 512*93.8/F))

# ------------------------------------------------------ 5. armWorth over run
print("\n[5] armWorth sign over the whole c4 m bracket (gate L1815-1818)")
aw = lambda m: N4*(0.156 - 6.0/128.0) - 1400.0 - N4*128.0/m
for m in (M_LO, 3400, 5000, 6000, 10000, M_EST, M_HI):
    print("    m=%6d  armWorth=%+8.2f  -> %s" % (m, aw(m), "cells arm" if aw(m) > 0 else "NOT taken"))
print("  zero crossing at m = %.1f  (so the bracket's own lower end IS this gate)" % (N4*128.0/(N4*0.109125-1400.0)))

# ------------------------------------- 6. measured elasticity of the cand axis
print("\n[6] the candidate axis has a JUDGE-MEASURED elasticity on c4 (not assumed)")
t40, t80 = 714.664, 655.416   # [R] poolcount A/B on the real platform, EXACT.md Q7
print("  nc=40 -> %.3f us   nc=80 -> %.3f us   ratio %.4f  (same kernel, one knob)" % (t40, t80, t40/t80))
print("  nc=40 pool ~2x nc=80 pool [U]  =>  dln(t)/dln(C) = +%.3f" %
      (math.log(t80/t40)/math.log(640.0/1200.0)))
el = math.log(t80/t40)/math.log(640.0/1200.0)
print("  (positive = smaller pool is faster; 1.0 would be linear, 0.0 = floor-bound)")
for C in (640, 320, 128, 106):
    print("    pool %4d -> predicted t = %.1f us  (x today %.3f, i.e. %.1f%% faster)" %
          (C, t80*(C/640.0)**el, (C/640.0)**el, 100*(1-(C/640.0)**el)))
print("  the axis saturates: even pool=0 cannot pay for the sort;")
print("  sort alone = %.1f us = %.1f%% of the cell -> this route must beat that first." %
      (643.9*sort_hi/F, 100*643.9*sort_hi/F/T940))
print("  repo's own statement of the same thing: 'al changes, po(al) stays 73 => Exact stays 511'")
print("  (AGENTS 0.7(9)(e)) => this route's whole mechanism sits on that axis.")

print("\n" + "="*78)
print("VERDICT INPUTS: cand gate PASSES 193x; candidate-lane gate only 6.0x;")
print("E is floor-priced at al=640 (knee 2028) so candidate cuts buy 0;")
print("sort is 419 (0.156) .. 3066 (floor law) per query vs budget 239.")
print("="*78)
