import io
L = io.open("ops/radius/v115-suffixlocal/op_host/radius.cpp", encoding="utf-8").read().splitlines()
for n, l in enumerate(L, 1):
    if any(k in l for k in ["ptr", "bx", "by", "batch", "Batch", "GetInputShape", "Dim"]):
        print(f"{n}: {l.strip()[:130]}")
