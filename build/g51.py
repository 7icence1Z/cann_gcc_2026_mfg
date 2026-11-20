import io, os
for p in ["ops/radius/v51-v22repeat/NOTES.md"]:
    if os.path.isfile(p):
        print("="*20, p)
        print(io.open(p, encoding="utf-8").read()[:2200])
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
print("="*20, "ledger 关于重复提交/随机性")
for i, l in enumerate(L, 1):
    if ("重随机" in l) or ("v51" in l) or ("同一变体" in l) or ("复现性" in l):
        print("%4d| %s" % (i, l.strip()[:200]))
