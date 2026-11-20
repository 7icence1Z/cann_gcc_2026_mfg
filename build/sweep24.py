import io
L = io.open("ops/radius/LEDGER.md", encoding="utf-8").read().splitlines()
print("总行数:", len(L))
for n in range(len(L)-24, len(L)+1):
    if 1 <= n <= len(L): print(f"{n}: {L[n-1][:190]}")
