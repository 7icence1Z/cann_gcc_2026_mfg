import io,re
sys=__import__("sys"); sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
rows=[l for l in L if l.startswith("  ") and ("segA/" in l or "!seg/" in l)]
print("rows",len(rows))
import collections
bad=collections.Counter()
for l in rows:
    tail=l[100:]
    for t in ("PAR-DIFF","REF-DIFF","AUDIT","DIRECT ","预测"):
        if t in l: bad[t]+=1
print("bad",dict(bad))
g=[l for l in rows if "GOLD-DIFF" in l]
print("gold-diff",len(g))
for l in g[:3]: print("  ",l.strip()[:120])
# thin coverage per grid
seen=collections.Counter()
for l in rows:
    f=l.split()
    if len(f)>3 and f[0].startswith(("c1-","c2-","c7-","c8-")):
        seen[(f[0],f[1],f[2])]+=1
print("thin=Y count",sum(1 for l in rows if l.split()[1]=="Y"),"thin=- count",sum(1 for l in rows if l.split()[1]=="-"))
print("direct>0 count",sum(1 for l in rows if l.split()[2]!="0(0)"))
