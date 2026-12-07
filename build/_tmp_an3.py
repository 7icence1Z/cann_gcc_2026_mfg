import io,sys,re
sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
rows=[l for l in L if l.startswith("  ") and ("segA/" in l or "!seg/" in l)]
print("== edge ==")
for l in rows:
    if l.split()[0].startswith("edge"): print(l.rstrip()[:150])
print()
print("== 四格判题拓扑(bn=20) 代表行 ==")
for l in rows:
    n=l.split()[0]
    if n.startswith(("c1-","c7-")) and "bx4" not in n: print(l.rstrip()[:150])
for l in rows:
    n=l.split()[0]
    if n.startswith("c2-") and "bx4by1" in n: print(l.rstrip()[:150])
for l in rows:
    n=l.split()[0]
    if n.startswith("c8-") and "bx1by4" in n: print(l.rstrip()[:150])
