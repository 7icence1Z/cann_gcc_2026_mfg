import io, os, time
from pathlib import Path
print("=== docs/ 与 docs/research/ 全部 md（按修改时间倒序）===")
rows = []
for d in ("docs", "docs/research"):
    for p in Path(d).glob("*.md"):
        st = p.stat()
        rows.append((st.st_mtime, str(p), st.st_size))
for t, p, sz in sorted(rows, reverse=True):
    print(f"{time.strftime('%H:%M', time.localtime(t))}  {sz:7d} B  {p}")

print()
print("=== hostsim 里 FAIL 打印点 ===")
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if "FAIL[" in l or "kth" in l:
        print(f"L{n}: {l[:170]}")
