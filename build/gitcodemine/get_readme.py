import json, urllib.request, os, hashlib

OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine"
os.makedirs(OUT, exist_ok=True)

URL = "https://api.gitcode.com/api/v5/repos/chenpengjhony/MfgOps-Cup/contents/Radius/README.md"
req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
with urllib.request.urlopen(req, timeout=30) as r:
    j = json.loads(r.read().decode("utf-8"))
import base64
raw = base64.b64decode(j["content"])
txt = raw.decode("utf-8")
open(os.path.join(OUT, "radius_readme.txt"), "w", encoding="utf-8", newline="\n").write(txt)
print("bytes", len(raw), "chars", len(txt), "sha", j["sha"])
