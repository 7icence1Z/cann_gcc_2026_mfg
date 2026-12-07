tb=[5.130,4.450,30.554,77.606,58.199,30.931,5.197,4.507]
t=[6.920,6.674,63.442,426.887,199.491,187.257,7.160,7.024]
import math
def s(x,b): return 100.0/(1.0+math.log(x/b)/math.log(1.5))
print("cell  t      tbest   score   score@best  dScore  t_for_+0.5mean  dPct")
for i,(a,b) in enumerate(zip(t,tb)):
    sc=s(a,b); sb=s(b,b)
    tgt=sc+4.0
    # invert: 100/tgt = 1+ln(t/b)/ln1.5
    ln=(100.0/tgt-1.0)*math.log(1.5)
    tn=b*math.exp(ln)
    print("c%d  %8.3f %7.3f %7.2f %8.2f %8.2f %12.3f %8.2f%%"%(i+1,a,b,sc,sb,sb-sc,tn,(tn/a-1)*100))
print("baseline mean score = %.3f ; all-best mean = %.3f"%(sum(s(a,b) for a,b in zip(t,tb))/8, 100.0))
