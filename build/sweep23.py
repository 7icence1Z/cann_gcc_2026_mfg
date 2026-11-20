import io
print("stamp:", io.open("build/last_submit.txt", encoding="utf-8").read().strip())
L = io.open("ops/radius/SHOTS.md", encoding="utf-8").read().splitlines()
print("=== SHOTS.md 末尾 6 行 ===")
for l in L[-6:]: print(l[:200])
