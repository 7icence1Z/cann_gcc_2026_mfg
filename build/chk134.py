import io
s = io.open("ops/radius/v134-closedlocal/op_kernel/radius.cpp", encoding="utf-8").read()
for k, ln in enumerate(s.splitlines()):
    if "args_.seg" in ln or "px[b + 1]" in ln or "px[b+1]" in ln or "ignSame" in ln and "=" in ln:
        print(k+1, ln.strip()[:120])
print("bytes:", len(s))
