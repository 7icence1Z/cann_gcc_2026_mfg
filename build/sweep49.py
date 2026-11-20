import io, re
t = io.open("tools/cannjudge.py", encoding="utf-8").read()
for n, l in enumerate(t.splitlines(), 1):
    if re.search(r"CANNJUDGE_AUTH|secret|auth\.txt|cookie|BASE|api/", l):
        print(f"{n}: {l[:150]}")
