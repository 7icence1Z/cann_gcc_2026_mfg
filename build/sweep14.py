import io, os
# 1) v112 里 RadiusFillRange 的签名
L = io.open("ops/radius/v112-prefilter/op_kernel/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if "RadiusFillRange" in l:
        print(f"v112 L{n}: {l[:150]}")
print()
# 2) 向量对照台里有没有 pxwin / 它是怎么生成的
for f in ("tools/radius_hostsim_vec.py", "build/mk_vec_hostsim.py"):
    if os.path.exists(f):
        s = io.open(f, encoding="utf-8").read()
        print(f"{f}: {len(s)} B  pxwin={'pxwin' in s}  policy14={'G_POLICY == 14' in s}  shim={'vec_shim' in s}")
