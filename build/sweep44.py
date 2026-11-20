import glob, os, io, re
ds = sorted(glob.glob("ops/radius/v*"))
print("\u53d8\u4f53\u6570:", len(ds))
print(", ".join(os.path.basename(d) for d in ds))
# \u53f0\u8d26\u91cc\u5f15\u7528\u4e86\u4f46\u4e0d\u5b58\u5728\u7684\u7f16\u53f7
t = io.open("ops/radius/LEDGER.md", encoding="utf-8").read()
refs = sorted(set(re.findall(r"\bv(\d{1,3})\b", t)), key=int)
exist = set(re.findall(r"v(\d{1,3})", " ".join(os.path.basename(d) for d in ds)))
missing = [r for r in refs if r not in exist]
print("\u53f0\u8d26\u5f15\u7528\u4f46\u65e0\u76ee\u5f55\u7684\u7f16\u53f7:", missing)
