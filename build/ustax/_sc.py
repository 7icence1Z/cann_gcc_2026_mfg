import math
tb=5.130
def sc(t): return 100.0/(1.0+math.log(t/tb)/math.log(1.5))
for t in (6.890,7.337,7.487,7.405,6.980):
    print(f"{t}  ratio={t/tb:.6f}  score={sc(t):.3f}")
print("d(7.337 vs 6.890) =", round(sc(7.337)-sc(6.890),3), " 均分差=", round((sc(7.337)-sc(6.890))/8,3))
print("d(7.405 vs 7.487) =", round(sc(7.405)-sc(7.487),3), " 均分差=", round((sc(7.405)-sc(7.487))/8,3))
