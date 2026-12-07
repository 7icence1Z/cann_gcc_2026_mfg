import json, urllib.request, base64, os, io, sys
OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine\ds"
H = {"User-Agent": "Mozilla/5.0"}
def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()
f = "cannjudge_sample_points.csv"
url = "https://api.gitcode.com/api/v5/repos/meipork/cann-learning-dataset/contents/" + f
j = json.loads(get(url).decode("utf-8", "replace"))
raw = base64.b64decode(j["content"])
open(os.path.join(OUT, f), "wb").write(raw)
txt = raw.decode("utf-8", "replace")
lines = txt.splitlines()
print("lines", len(lines))
print("HDR:", lines[0][:400])
hits = [l for l in lines if "radius" in l.lower()]
out = io.StringIO()
for h in hits:
    out.write(h + "\n")
print("RADIUS LINES:", len(hits))
open(r"D:\cann_gcc_2026_mfg\build\gitcodemine\sample_radius.txt", "w", encoding="utf-8", newline="\n").write(out.getvalue())
