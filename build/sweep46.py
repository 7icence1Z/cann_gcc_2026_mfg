import io, re
t = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
for n, l in enumerate(t.splitlines(), 1):
    if re.search(r"v4[0-9]\b|v5[0-9]\b|1095|54375|0\.543|填 1095", l):
        print(f"{n}: {l[:165]}")
