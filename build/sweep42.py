import io, re, glob, os
p = "ops/radius/v84-suffixwin/op_host/radius.cpp"
L = io.open(p, encoding="utf-8").read().splitlines()
print(p, len(L), "lines")
for n, l in enumerate(L, 1):
    if re.search(r"(shape|GetDim|d3|dim|dtype|DataType|ignoreSame|max_num|k\b|E\b|SetDim|Axes|blockDim|bx|by)\s*[=(]", l) or "shape" in l:
        print(f"{n}: {l[:150]}")
