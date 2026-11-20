import io, re
h = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
m = re.search(r"pol_val\s*=\s*\{(.*?)\}", h, re.S)
print(m.group(1).strip()[:1200] if m else "no dict")
i = h.find("POL = {")
print("---- POL ----")
print(h[i:i+900] if i >= 0 else "")
