import io, re
t = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
print("\u5e26\u53d8\u4f53\u53f7 + \u8bfb\u6570\u7684\u884c\uff08\u5168\u90e8\uff09:")
for n, l in enumerate(t.splitlines(), 1):
    if re.search(r"v(4[3-9]|5[0-9]|6[0-9]|7[0-9])\b", l):
        print(f"{n}: {l[:170]}")
