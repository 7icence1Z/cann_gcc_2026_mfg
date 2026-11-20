import io, re
s = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
L = s.splitlines()
print("=== 台账里所有出现 precision / 0.xx 的行（含变体名）===")
pat = re.compile(r"0\.\d{3,5}")
for n, l in enumerate(L, 1):
    if pat.search(l) and ("v1" in l or "v2" in l or "v4" in l or "v8" in l or "v9" in l or "prec" in l or "用例 2" in l or "c2" in l):
        print(f"L{n}: {l[:200]}")
