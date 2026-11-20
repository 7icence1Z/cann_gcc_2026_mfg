import io, re
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
L = s.splitlines()
for n, ln in enumerate(L):
    if "G_POLICY" in ln or "case 28" in ln or "__G_POLICY__" in ln:
        print(n+1, ln.rstrip()[:120])
