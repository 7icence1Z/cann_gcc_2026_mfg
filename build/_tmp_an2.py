import io,sys,collections
sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
rows=[l for l in L if l.startswith("  ") and ("segA/" in l or "!seg/" in l)]
byb=collections.Counter(); gb=collections.Counter()
for l in rows:
    f=l.split(); name=f[0]
    m=__import__("re").search(r"bx(\d+)by(\d+)",name)
    if not m: key="edge"
    else: key="bx%sy%s"%(m.group(1),m.group(2))
    byb[key]+=1
    if "GOLD-DIFF" in l: gb[key]+=1
print("组 -> 用例数/金黄不符:")
for k in sorted(byb): print("  %-10s %3d   %3d"%(k,byb[k],gb[k]))
# 每格 direct 覆盖
cov=collections.Counter()
for l in rows:
    f=l.split(); nm=f[0]
    if nm[:2] in ("c1","c2","c7","c8") and len(nm)>2 and nm[2]=="-":
        cov[(nm[:2],f[1],f[2])]+=1
print("四格 thin/direct 分布:",dict(cov))
