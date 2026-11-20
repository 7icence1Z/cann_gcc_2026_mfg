import io
L = io.open("build/fire.py", encoding="utf-8").read().splitlines()
print("LINES", len(L))
for n, l in enumerate(L, 1):
    if n <= 30 or "argv" in l or "add_argument" in l or "identifier" in l.lower()[:60]:
        print(f"{n}: {l[:130]}")
