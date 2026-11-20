import io, re
for d in ["v84-suffixwin", "v117b-vec-suffix"]:
    p = "ops/radius/%s/op_kernel/radius.cpp" % d
    L = io.open(p, encoding="utf-8").read().splitlines()
    print("=====", d, len(L), "lines")
    for n, l in enumerate(L, 1):
        if re.search(r"Gather|WholeReduceMax|Duplicate|DataCopy|SetFlag|WaitFlag|PipeBarrier|blk|Bulk|VEC|vec|Compare|Select|Mask|mask|For\(", l):
            print(f"{n}: {l.strip()[:125]}")
