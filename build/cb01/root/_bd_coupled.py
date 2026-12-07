import math
t0 = lambda B: 3.466 + 0.0812*(B-1)
LB = math.log(1.5); GHZ=1.803  # cycles per ns
def run(m, body_cyc, prep, tbest, tag):
    print(f"--- {tag}  m={m} tbest={tbest} ---")
    best=None
    for B in (20,12,10,8,6,5,4,3,2,1):
        n = math.ceil(m/B)
        body = n*body_cyc/GHZ/1000.0
        t = t0(B)+prep+body
        r = t/tbest; sc = 100.0/(1+math.log(r)/LB)
        if best is None or sc>best[2]: best=(B,t,sc)
        print(f"  B={B:2d} n={n:3d} t0={t0(B):5.3f} body={body:6.3f} prep={prep:5.3f} -> {t:6.3f}us  {r:5.3f}x  score {sc:5.2f}")
    print(f"  ==> 最优 B={best[0]}  {best[1]:.3f}us  score {best[2]:.2f}\n")
print("c1/c7  m=75\n")
run(75, 1240, 1.381, 5.130, "现状 body=1240（v940）")
run(75,  150, 1.381, 5.130, "plan-a 后 body=150")
run(75,   90, 0.790, 5.130, "plan-a + prep 压到 0.79")
print("c2/c8  m=20（每核 1 条 @B=20）\n")
run(20, 13032, 1.381, 4.527, "现状 body=13032")
run(20,  1300, 1.381, 4.527, "plan-a 后 body=1300")
run(20,   200, 0.790, 4.527, "plan-a + prep 0.79")
