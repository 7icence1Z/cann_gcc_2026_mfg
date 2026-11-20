import io
for d in ["v42-localj", "v43-pxbatch"]:
    p = "ops/radius/%s/NOTES.md" % d
    L = io.open(p, encoding="utf-8").read().splitlines()
    print("="*20, p, len(L), "lines")
    for n in range(1, min(14, len(L)) + 1):
        print(f"{n}: {L[n-1][:160]}")
