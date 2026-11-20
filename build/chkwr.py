import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    if "* K" in ln or "*K" in ln or "case 16:" in ln or "rmlocal" in ln:
        print(n+1, ln.rstrip()[:130])
