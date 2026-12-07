import io, sys, re
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
t1, t2 = {}, {}
for l in L:
    m = re.match(r"^   (\S+)\s+(\S+)\s+(par|new|hoist)\s+(.*)$", l)
    if not m:
        continue
    f = m.group(4).split()
    slot = t1 if len(f) == 13 else t2
    slot[(m.group(1), m.group(2), m.group(3))] = [x for x in f if x not in ("OK", "/")]
print("t1", len(t1), "t2", len(t2))
KEYS1 = set((a, b) for a, b, c in t1)
print("t1 cells", len(KEYS1))
bad1 = [k for k in KEYS1 if t1.get(k + ('par',)) != t1.get(k + ('new',))]
print("① par/new 全字段不同的组:", bad1)
KES2 = set((a, b) for a, b, c in t2)
bad2 = [k for k in KES2 if t2.get(k + ('par',)) != t2.get(k + ('new',))]
print("② par/new 全字段不同的组:", bad2, " (共 %d 组)" % len(KES2))
print("② hoist 与 par 相同的组:", sum(1 for k in KES2 if t2.get(k + ('par',)) == t2.get(k + ('hoist',))))
# 挑 c6-10400 j16 的 ② 三行打印
for v in ("par", "new", "hoist"):
    print("②  c6-10400 j16 %-5s %s" % (v, " ".join(t2[('c6-10400', 'j16', v)])))
