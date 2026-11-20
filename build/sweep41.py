import io
L = io.open("ops/radius/v84-suffixwin/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
import re
for n, l in enumerate(L, 1):
    if re.search(r"pxT|pyT|px\b|py\b|DataCopy|MAXB|blockDim|bx|by\b", l):
        print(f"{n}: {l[:150]}")
