import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
t1, t2 = {}, {}
for l in L:
    m = re.match(r"^   (\S+)\s+(\S+)\s+(par|new|hoist)\s+(.*)$", l)
    if not m:
        continue
    f = [x for x in m.group(4).split() if x not in ("OK", "/")]
    (t1 if len(f) == 13 else t2)[(m.group(1), m.group(2), m.group(3))] = f
print("① %d 行 / %d 组   ② %d 行 / %d 组" % (len(t1), len(set((a,b) for a,b,c in t1)),
      len(t2), len(set((a,b) for a,b,c in t2))))
C1 = sorted(set((a, b) for a, b, c in t1))
ex = {k: v[9:13] for k, v in t1.items()}          # m4q, m4槽, 命中, 核ok
bo = {k: v[:8] for k, v in t1.items()}            # 布尔/覆盖 8 列
print("① 执行列 par!=new:", [k for k in C1 if ex.get(k+('par',)) != ex.get(k+('new',))])
print("① 布尔列 par!=new 的组数:", sum(1 for k in C1 if bo[k+('par',)] != bo[k+('new',)]))
C2 = sorted(set((a, b) for a, b, c in t2))
print("② par!=new:", [k for k in C2 if t2.get(k+('par',)) != t2.get(k+('new',))])
print("② hoist==par 的组:", [k for k in C2 if t2.get(k+('par',)) == t2.get(k+('hoist',))])
