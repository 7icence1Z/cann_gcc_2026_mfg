import io
s = io.open("data/statements.md", encoding="utf-8").read()
L = s.splitlines()
# locate radius section
st = None
for n, l in enumerate(L):
    if "Radius" in l and ("##" in l or "###" in l or "\u7b97\u5b50" in l):
        print("HDR", n+1, l[:100])
print("total lines:", len(L))
