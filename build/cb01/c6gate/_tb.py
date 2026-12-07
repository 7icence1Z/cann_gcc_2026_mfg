import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
t1, t2 = {}, {}
for l in L:
    m = re.match(r"^   (\S+)\s+(\S+)\s+(par|new|hoist)\s+(.*)$", l)
    if not m:
        continue
    f = [x for x in m.group(4).split() if x not in ("OK", "/")]
    (t1 if len(f) == 14 else t2)[(m.group(1), m.group(2), m.group(3))] = f
print("① rows", len(t1), " ② rows", len(t2))
C1 = set((a, b) for a, b, c in t1)
print("① 组合数", len(C1))
# ① 的执行列 = 最后 4 个（m4q, m4slots, hits, 核数）
ex = {k: v[-4:] for k, v in t1.items()}
print("① par/new 执行列不同的组:", [k for k in C1 if ex.get(k + ('par',)) != ex.get(k + ('new',))])
print("① par/new 布尔列(前 8)不同的组数:",
      sum(1 for k in C1 if t1[k + ('par',)][:8] != t1[k + ('new',)][:8]))
C2 = set((a, b) for a, b, c in t2)
print("② 组合数", len(C2), " par/new 全字段不同:", [k for k in C2 if t2.get(k + ('par',)) != t2.get(k + ('new',))])
print("② hoist==par 的组数:", sum(1 for k in C2 if t2.get(k + ('par',)) == t2.get(k + ('hoist',))))
for k in [('c6-10400', 'r0.126.i0'), ('c6-52k', 'r0.126.i0'), ('c6-10400', 'r2.i0')]:
    for v in ("par", "new", "hoist"):
        if (k[0], k[1], v) in t2:
            print("②  %-10s %-11s %-5s %s" % (k[0], k[1], v, " ".join(t2[(k[0], k[1], v)])))
