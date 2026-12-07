import io,sys
sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
rows=[l for l in L if l.startswith("  ") and ("segA/" in l or "!seg/" in l)]
keep=["c1-sp-k32-nig-bx1by1","c1-de-k60-nig-bx1by1","c7-sp-k32-nig-bx1by1",
      "c2-de-k32-nig-bx4by4","c2-sp-k32-nig-bx4by4","c8-sp-k32-nig-bx1by4","c8-de-k32-nig-bx1by4",
      "mask-c2-k25-nig-bx4by4","mask-c8-k25-nig-bx1by4","edge-k64-c8","edge-k8-c8"]
for l in rows:
    f=l.split()
    if f[0] in keep and ("(20)" in f[2]): print(l.rstrip())
