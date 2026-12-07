import io,sys
sys.stdout.reconfigure(encoding="utf-8")
L=io.open(r"build\v2158_verify.log",encoding="utf-8").read().split("\n")
rows=[l for l in L if l.startswith("  ") and ("segA/" in l or "!seg/" in l)]
want=["mask-c2-k5-nig","mask-c2-k10-nig","mask-c2-k25-nig","mask-c2-k40-nig","mask-c2-k63-nig","mask-c8-k25-nig"]
for l in rows:
    f=l.split()
    if any(f[0].startswith(w) for w in want) and "by4" in f[0]:
        print(l.rstrip())
