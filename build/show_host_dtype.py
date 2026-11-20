import io, re
f = "ops/radius/v115-suffixlocal/op_host/radius.cpp"
L = io.open(f, encoding="utf-8").read().splitlines()
pat = re.compile(r"DT_|dtype|Dtype|Fp16|isFp16|GetDim|GetDataType|bf16|BF16|attr|Attr|GetFloat|GetInt|GetBool")
for i, ln in enumerate(L, 1):
    if pat.search(ln):
        print("%4d  %s" % (i, ln.rstrip()))
