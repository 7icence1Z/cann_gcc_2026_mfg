import io
h = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
for k, ln in enumerate(h.splitlines()):
    if "case 21:" in ln or "a.bx =" in ln or "a.by =" in ln or "__SEG_ASSIGN__" in ln:
        print(k+1, ln.strip()[:150])
