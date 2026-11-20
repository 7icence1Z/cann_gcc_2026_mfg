import io, os
for v in ["v42", "v43"]:
    d = "ops/radius/" + v
    if not os.path.isdir(d):
        print(v, "\u4e0d\u5b58\u5728"); continue
    p = os.path.join(d, "NOTES.md")
    if os.path.exists(p):
        L = io.open(p, encoding="utf-8").read().splitlines()
        print("="*20, p, len(L), "lines")
        for n in range(1, min(16, len(L)) + 1):
            print(f"{n}: {L[n-1][:150]}")
    else:
        print(v, "no NOTES")
