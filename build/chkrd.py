import io
L = io.open("tools/radius_hostsim.py", encoding="utf-8").read().splitlines()
for n, ln in enumerate(L):
    t = ln.strip()
    if t.startswith("static float rd(") or "float rd(const" in t or "struct CaseIn" in t or ("bool fp16" in t) or ("int fp16" in t) or ("dtype" in t and ";" in t):
        print(n+1, ln.rstrip()[:130])
