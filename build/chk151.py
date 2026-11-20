import io
s = io.open("ops/radius/v151-closedby/op_kernel/radius.cpp", encoding="utf-8").read()
for k, ln in enumerate(s.splitlines()):
    if "seg" in ln.lower() or "px[b" in ln:
        print("K", k+1, repr(ln[:110]))
h = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
for k, ln in enumerate(h.splitlines()):
    if "bxmode" in ln or "RADIUS_BXMODE" in ln or "a.seg =" in ln:
        print("H", k+1, repr(ln[:130]))
