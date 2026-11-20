import io, re
for p in ["ops/radius/CONTRACT.md", "data/statements.md"]:
    try:
        t = io.open(p, encoding="utf-8").read()
    except Exception as e:
        print(p, e); continue
    print("="*25, p, len(t.splitlines()), "lines")
    L = t.splitlines()
    for n, l in enumerate(L, 1):
        if re.search(r"\br\b.*(shape|张量|标量|scalar|\[)|半径|radius|ignore_same|ptr_x|ptr_y", l):
            print(f"{n}: {l[:170]}")
