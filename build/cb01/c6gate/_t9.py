import io, sys, re, collections
sys.stdout.reconfigure(encoding="utf-8")
L = io.open(r"build/cb01/c6gate/COV_REPORT.txt", encoding="utf-8").read().split("\n")
rows = []
for l in L:
    m = re.match(r"^   (\S+)\s+(\S+)\s+(par|new|hoist)\s+(.*)$", l)
    if m:
        rows.append((m.group(1), m.group(2), m.group(3), m.group(4)))
print("t1 rows", len(rows))
keys = set((a, b) for a, b, c, d in rows)
print("cells", len(keys))
print("runs by var", collections.Counter(c for a, b, c, d in rows))
# 对每个 (fixture,density) 比较 par 与 new 的整行（去掉 var 字段）
d = {}
for a, b, c, e in rows:
    d[(a, b, c)] = e.split()
same = 0
diff = []
for (a, b) in keys:
    if (a, b, 'par') in d and (a, b, 'new') in d:
        if d[(a, b, 'par')] == d[(a, b, 'new')]:
            same += 1
        else:
            diff.append((a, b))
print("par==new 的 (fixture,density) 组:", same, " 不同的:", len(diff), diff)
