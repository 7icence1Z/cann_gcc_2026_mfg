import io
L = io.open("docs/research/us_engineering.md", encoding="utf-8").read().splitlines()
print("=== us_engineering.md L300-340（预筛）===")
for n in range(300, 341):
    if n <= len(L): print(f"{n}: {L[n-1]}")
