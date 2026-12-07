import math
tb=32.367; t0=69.754
def sc(t): 
    r=t/tb; l=math.log(r); q=l/0.405465; s=100.0/(1.0+q); return r,l,q,s
print("baseline", t0, ["%.4f"%x for x in sc(t0)])
for pct in (5,8,12,17,20,25):
    t=t0*(1-pct/100.0); r,l,q,s=sc(t)
    print("-%2d%% -> %7.3f us | ratio %.4f | ln %.5f | /ln1.5 %.4f | +1 %.4f | score %.2f | d_cell %+.2f | d_avg %+.3f"%(pct,t,r,l,q,q+1,s,s-sc(t0)[3],(s-sc(t0)[3])/8))
