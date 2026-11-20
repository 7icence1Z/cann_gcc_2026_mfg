import io
s = io.open("README.md", encoding="utf-8").read()
for l in s.splitlines():
    if "legacy-eigh/" in l or "fetch_tbest_hist.py    ★" in l:
        print(repr(l))
print("count legacy-eigh/:", s.count("legacy-eigh/"))
