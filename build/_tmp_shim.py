import io,sys
sys.stdout.reconfigure(encoding="utf-8")
for p in ("build/research/2dtile/shim2dt.h","build/v2154_shim.h"):
    s=io.open(p,encoding="utf-8").read()
    print(p, {k:s.count(k) for k in ("MrgSort","Sort32","MrgSortSrcList","MTE2_S")})
for p in ("ops/radius/v2154-us4-turbo/op_kernel/radius.cpp","ops/radius/v2158-us4-deep/op_kernel/radius.cpp"):
    s=io.open(p,encoding="utf-8").read()
    print(p, {k:s.count(k) for k in ("MrgSort(","Sort32(","MrgSortSrcList")})
