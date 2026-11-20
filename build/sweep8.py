import io
s = io.open("build/mk_v110.py", encoding="utf-8").read().splitlines()
print("=== L160-200（锚点与 dispatch）===")
for n in range(160, min(200, len(s))):
    print(f"{n}: {s[n-1][:170]}")
