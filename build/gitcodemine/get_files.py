import json, urllib.request, base64, os, sys

OUT = r"D:\cann_gcc_2026_mfg\build\gitcodemine"
os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}

def get(url):
    req = urllib.request.Request(url, headers=H)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read().decode("utf-8", "replace")

targets = [
 ("https://api.gitcode.com/api/v5/repos/chenpengjhony/MfgOps-Cup/contents/Radius/code/op_kernel/radius.cpp", "mfg_radius.cpp"),
 ("https://api.gitcode.com/api/v5/repos/chenpengjhony/MfgOps-Cup/contents/Radius/tests/ascendoptest_cases.py", "mfg_cases.py"),
]
for url, name in targets:
    try:
        j = json.loads(get(url))
        raw = base64.b64decode(j["content"])
        p = os.path.join(OUT, name)
        open(p, "wb").write(raw)
        lines = raw.decode("utf-8", "replace").count("\n") + 1
        print(name, "bytes", len(raw), "lines", lines)
    except Exception as e:
        print("FAIL", name, type(e).__name__, e)
