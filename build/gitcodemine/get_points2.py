import json, urllib.request, base64, os, io, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine\ds"
p = os.path.join(OUT, "cannjudge_sample_points.csv")
txt = open(p, encoding="utf-8-sig").read()
lines = txt.splitlines()
print("lines", len(lines))
print("HDR:", lines[0][:600])
hits = [l for l in lines if "radius" in l.lower()]
print("RADIUS LINES:", len(hits))
for h in hits:
    print(">>", h)
